const manifest = {"name":"Wand Bridge"};
const API_VERSION = 3;
const internalAPIConnection = window.__DECKY_SECRET_INTERNALS_DO_NOT_USE_OR_YOU_WILL_BE_FIRED_deckyLoaderAPIInit;
if (!internalAPIConnection) {
    throw new Error('[@decky/api]: Failed to connect to the loader as as the loader API was not initialized. This is likely a bug in Decky Loader.');
}
let api;
try {
    api = internalAPIConnection.connect(API_VERSION, manifest.name);
}
catch {
    api = internalAPIConnection.connect(1, manifest.name);
    console.warn(`[@decky/api] Requested API version ${API_VERSION} but the running loader only supports version 1. Some features may not work.`);
}
if (api._version != API_VERSION) {
    console.warn(`[@decky/api] Requested API version ${API_VERSION} but the running loader only supports version ${api._version}. Some features may not work.`);
}
const callable = api.callable;
const definePlugin = (fn) => {
    return (...args) => {
        return fn(...args);
    };
};

function account() {
    try {
        const id = App.GetCurrentUser().strSteamID;
        if (!/^\d{17}$/.test(id))
            return 0;
        return Number(BigInt(id) & 0xffffffffn);
    }
    catch {
        return 0;
    }
}
function remember(who, id, enabled) {
    if (!who)
        return false;
    const key = "wand-bridge:selected:" + who + ":" + id;
    try {
        if (enabled === true)
            localStorage.setItem(key, "1");
        if (enabled === false)
            localStorage.removeItem(key);
        return localStorage.getItem(key) === "1";
    }
    catch {
        return false;
    }
}
function currentGame() {
    try {
        return Number(SteamUIStore.MainRunningAppID) || 0;
    }
    catch {
        return 0;
    }
}
function disk(data, id) {
    return data ? (data[id] || "default") : "unknown";
}
function classify(g, value) {
    return value === undefined ? "unknown" : value === "" ? "default" : value === g.cmd ? "bridge" : g.legacy.includes(value) ? "legacy" : "custom";
}
function switchOn(live) {
    return live === "bridge" || live === "legacy";
}
function observe(id, update, apps = SteamClient.Apps) {
    let active = true;
    const sub = apps.RegisterForAppDetails(id, d => {
        if (active && typeof d.strLaunchOptions === "string")
            update(d.strLaunchOptions);
    });
    return () => { active = false; sub.unregister(); };
}
function describe(live, saved) {
    if (live === "custom" || saved === "custom")
        return "Custom launch options preserved";
    if (live === "unknown")
        return "Waiting for Steam";
    if (saved === "unknown")
        return "Cannot verify saved options";
    if (live === "bridge" && saved !== "bridge")
        return "On in Steam · Waiting for disk save";
    if (live === "default" && saved === "bridge")
        return "Off in Steam · Bridge still on disk";
    if (live !== saved)
        return "Steam and saved settings differ";
    if (live === "legacy")
        return "Legacy launcher · Update recommended";
    return live === "bridge" ? "Verified · Saved by Steam" : "Standard Steam launch";
}
async function save(g, enable, expected, who, read, fetch, write, user = account, wait = (ms) => new Promise(r => setTimeout(r, ms))) {
    const prev = classify(g, expected);
    const goal = enable ? "bridge" : "default";
    const target = enable ? g.cmd : "";
    if (!who || prev === "custom")
        return "Cannot safely change this setting.";
    const before = disk(await fetch(), g.id);
    if (before === "custom" || before === "unknown")
        return "Saved options unavailable or custom. Nothing changed.";
    if (user() !== who || read() !== expected)
        return "Steam settings changed. Check again.";
    write(target);
    for (let i = 0; i < 10; i++) {
        await wait(i < 3 ? 400 : 1100);
        if (user() !== who)
            return "Steam account changed. Check again.";
        const stored = disk(await fetch(), g.id);
        const value = read();
        if (user() !== who || stored === "custom" || classify(g, value) === "custom")
            return "Settings changed. Check again.";
        if (value === target && stored === goal)
            return "";
        if (i === 9) {
            if (value === target || stored === goal)
                return describe(classify(g, value), stored);
            return "Steam did not apply the change. Recheck or try again.";
        }
    }
    return "";
}
function setupStep(percent) {
    const titles = ["Checking your Deck", "Getting prerequisites", "Preparing Proton", "Setting up .NET", "Installing Wand", "Finishing setup"];
    const index = [5, 40, 52, 78, 96].filter(mark => percent >= mark).length;
    return { step: index + 1, title: titles[index] };
}
function duration(seconds) {
    return Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
}

const savedOptions = callable("saved_options");
const checkComponent = callable('check_component');
const showClient = callable("show_client");
const prepareSignin = callable("prepare_signin");
const desktopMenu = callable("desktop_menu");
const closeOldSignin = callable("close_old_signin");
const setupState = callable("install_state");
const installWand = callable("install_wand");
const scan = callable("scan");
function Entry({ g, nativeId, ready, saved, verify }) {
    const [opts, set] = SP_REACT.useState();
    const saving = SP_REACT.useRef(false);
    const [error, say] = SP_REACT.useState("");
    const [writing, working] = SP_REACT.useState(false);
    const [target, goal] = SP_REACT.useState();
    const latest = SP_REACT.useRef(undefined);
    const [refreshDetails, refresh] = SP_REACT.useState(0);
    SP_REACT.useEffect(() => {
        try {
            const stop = observe(g.id, value => { latest.current = value; set(value); });
            return () => { latest.current = undefined; stop(); };
        }
        catch {
            latest.current = undefined;
            set(undefined);
            say("Steam app details unavailable");
        }
    }, [g.id, refreshDetails]);
    const live = classify(g, opts);
    const on = switchOn(live);
    const blocked = [saved, live].some(v => v === "custom" || v === "unknown");
    const verified = live === "bridge" && saved === "bridge";
    const wanted = remember(account(), g.id);
    const lost = wanted && live === "default" && saved === "default";
    const mismatch = live !== saved || live === "legacy" || lost;
    SP_REACT.useEffect(() => { if (verified)
        remember(account(), g.id, true); }, [verified, g.id]);
    const pending = !!target && (live !== target || saved !== target);
    SP_REACT.useEffect(() => {
        if (writing || !target || pending)
            return;
        goal(undefined);
        say("");
    }, [target, pending, writing]);
    SP_REACT.useEffect(() => {
        if (!writing && !pending && live === saved)
            return;
        if (blocked)
            return;
        const timer = setInterval(() => refresh(i => i + 1), writing ? 2500 : 10000);
        return () => clearInterval(timer);
    }, [writing, pending, live, saved, blocked]);
    const read = () => latest.current;
    async function change(enable) {
        if (saving.current || opts === undefined || blocked || (enable && !ready))
            return;
        saving.current = true;
        working(true);
        say("");
        goal(enable ? "bridge" : "default");
        try {
            const who = account();
            const message = await save(g, enable, opts, who, read, verify, v => {
                SteamClient.Apps.SetAppLaunchOptions(g.id, v);
                if (!enable)
                    remember(who, g.id, false);
            });
            say(message);
            if (message)
                refresh(i => i + 1);
        }
        catch {
            say("Steam did not confirm the change. Recheck before launch.");
        }
        finally {
            saving.current = false;
            working(false);
        }
    }
    const label = writing ? "Saving and checking Steam…" : live !== saved ? describe(live, saved) : pending && error ? "Steam did not apply the change. Recheck this game." : error && !target ? error : lost ? "Previously selected · Steam command missing" : describe(live, saved);
    return SP_JSX.jsxs(SP_JSX.Fragment, { children: [SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ToggleField, { label: g.name, checked: on, disabled: writing || blocked || (!ready && !on), description: nativeId === g.id ? "Last launch used native Linux · " + label : label, onChange: enable => void change(enable) }) }), !writing && !blocked && (mismatch || pending) && SP_JSX.jsxs(SP_JSX.Fragment, { children: [SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", onClick: () => { refresh(i => i + 1); say(""); void verify(); }, children: "Recheck this game" }) }), ready && !verified && SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", onClick: () => void change(true), children: "Repair launch option" }) }), lost && SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", onClick: () => { remember(account(), g.id, false); goal(undefined); say(""); void verify(); }, children: "Keep disabled" }) }), (on || saved === "bridge" || saved === "legacy") && SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", onClick: () => void change(false), children: "Remove bridge option" }) })] })] });
}
const controls = callable("controls");
const setWindow = callable("set_window");
function ModRow({ m, busy, send }) {
    const [confirm, ask] = SP_REACT.useState(false);
    const [draft, edit] = SP_REACT.useState();
    const action = { op: "change", id: m.id, name: m.name, kind: m.kind };
    const disabled = m.disabled || busy;
    if (m.kind === "toggle")
        return SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ToggleField, { label: m.name, checked: m.checked, disabled: disabled, onChange: value => send({ ...action, value }) }) });
    const numeric = m.kind === "number" || m.kind === "slider";
    if (!numeric && m.kind !== "button")
        return SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsxs("div", { children: [m.name, " \u00B7 Use window mode"] }) });
    const value = draft ?? m.value;
    const n = Number(value);
    const valid = !numeric || (value.trim() !== "" && Number.isFinite(n) && (m.min == null || n >= Number(m.min)) && (m.max == null || n <= Number(m.max)));
    const verb = m.kind === "slider" ? "Set" : m.verb;
    return SP_JSX.jsxs(SP_JSX.Fragment, { children: [numeric && SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.TextField, { label: m.name, value: value, disabled: disabled || confirm, description: m.min != null && m.max != null ? "Range " + m.min + " – " + m.max : undefined, onChange: e => edit(e.target.value) }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsxs(DFL.ButtonItem, { layout: "below", disabled: disabled || !valid, description: confirm ? "May change save data. Confirm only in a single-player session." : !valid ? "Enter a value in range." : undefined, onClick: () => {
                        if (!confirm) {
                            ask(true);
                            return;
                        }
                        ask(false);
                        send({ ...action, confirm: true, value: numeric ? n : undefined });
                        edit(undefined);
                    }, children: [confirm ? "Confirm · " : "", numeric ? verb + " " + value + " · " + m.name : m.name] }) }), confirm && SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", onClick: () => ask(false), children: "Cancel" }) })] });
}
function NativePanel({ s, busy, send }) {
    const [choice, choose] = SP_REACT.useState();
    const pending = s.items?.find(m => m.name === choice?.name && m.checked !== choice?.value);
    return SP_JSX.jsxs(DFL.PanelSection, { title: "Native Linux controls", children: [SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx("div", { children: s.message }) }), s.items?.map(m => SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ToggleField, { label: m.name, checked: m.checked, disabled: busy || !!pending, onChange: value => choose({ name: m.name, value }) }) }, m.name)), pending && choice && SP_JSX.jsxs(SP_JSX.Fragment, { children: [SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsxs(DFL.ButtonItem, { layout: "below", disabled: busy, description: "Only confirm in a trusted single-player game. Changes may affect saves.", onClick: () => { choose(undefined); if (String(currentGame()) === s.app)
                                send({ op: "change", name: choice.name, value: choice.value, confirm: true }); }, children: [choice.value ? "Enable " : "Disable ", choice.name] }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", onClick: () => choose(undefined), children: "Cancel" }) })] })] });
}
function SetupProgress({ state }) {
    const { step, title } = setupStep(state.percent);
    const quiet = state.quiet ?? 0;
    return SP_JSX.jsxs("div", { style: { padding: "4px 0", lineHeight: 1.4 }, children: [SP_JSX.jsxs("div", { style: { display: "flex", justifyContent: "space-between", fontSize: 13, color: "#b5d7f4" }, children: [SP_JSX.jsxs("span", { children: ["Step ", step, " of 6"] }), SP_JSX.jsxs("span", { children: [duration(state.elapsed ?? 0), " elapsed"] })] }), SP_JSX.jsx("div", { style: { display: "flex", gap: 4, margin: "9px 0 12px" }, children: [1, 2, 3, 4, 5, 6].map(i => SP_JSX.jsx("div", { style: { height: 5, flex: 1, borderRadius: 3, background: i < step ? "#65d2b3" : i === step ? "#70bfff" : "#425565" } }, i)) }), SP_JSX.jsx("div", { style: { fontSize: 17, fontWeight: 600 }, children: title }), SP_JSX.jsx("div", { style: { fontSize: 14, marginTop: 5 }, children: state.message }), state.detail && SP_JSX.jsx("div", { style: { fontSize: 13, marginTop: 4 }, children: state.detail }), SP_JSX.jsxs("div", { style: { fontSize: 13, color: "#bfd4e4", marginTop: 9 }, children: ["Last update ", quiet < 3 ? "just now" : duration(quiet) + " ago"] }), SP_JSX.jsxs("div", { style: { fontSize: 13, marginTop: 8 }, children: [step === 4 ? "The .NET installers can run silently for several minutes. " : "", "You can close this menu. Keep Steam running and the Deck awake."] })] });
}
function Panel() {
    const [r, show] = SP_REACT.useState();
    const [s, status] = SP_REACT.useState({ phase: "idle", message: "" });
    const [err, say] = SP_REACT.useState("");
    const [busy, lock] = SP_REACT.useState(false);
    const [group, expand] = SP_REACT.useState("");
    const [setup, progress] = SP_REACT.useState();
    const [desktopError, desktopMessage] = SP_REACT.useState("");
    const [installing, working] = SP_REACT.useState(false);
    async function install() {
        if (installing || setup?.phase === "running")
            return;
        working(true);
        try {
            progress(await installWand());
            say("");
        }
        catch {
            say("Could not start setup. Reopen Decky and retry.");
        }
        finally {
            working(false);
        }
    }
    SP_REACT.useEffect(() => {
        let alive = true;
        async function tick() {
            try {
                const state = await setupState();
                if (!alive)
                    return;
                progress(state);
                if (state.phase === "done")
                    await refresh();
            }
            catch {
                if (alive)
                    say("Setup unavailable. Reopen Decky.");
            }
        }
        if (!setup)
            void tick();
        if (setup?.phase === "done")
            void refresh();
        const id = setup?.phase === "running" ? setInterval(() => void tick(), 2200) : undefined;
        return () => { alive = false; clearInterval(id); };
    }, [setup?.phase]);
    const [query, search] = SP_REACT.useState("");
    const [page, setPage] = SP_REACT.useState(0);
    const [library, browse] = SP_REACT.useState(false);
    const [checked, didCheck] = SP_REACT.useState(false);
    const [snapshot, setSnapshot] = SP_REACT.useState(null);
    const [owner, setOwner] = SP_REACT.useState(0);
    const revision = SP_REACT.useRef(0);
    async function verify() {
        const who = account(), rev = ++revision.current;
        const data = who ? await savedOptions(who).catch(() => null) : null;
        if (account() !== who)
            return null;
        if (rev === revision.current) {
            setOwner(who);
            setSnapshot(data);
            didCheck(true);
        }
        return data;
    }
    SP_REACT.useEffect(() => {
        if (!library)
            return;
        void verify();
        const id = setInterval(() => void verify(), 3500);
        return () => clearInterval(id);
    }, [library]);
    const [note, notify] = SP_REACT.useState("");
    const running = SP_REACT.useRef(false), pending = SP_REACT.useRef(null);
    async function refresh() {
        try {
            show(await scan());
            say("");
        }
        catch {
            say("Cannot read the Deck library. Check backend logs.");
        }
    }
    async function send(a) {
        if (running.current) {
            if (a.op !== "status" && !pending.current) {
                pending.current = a;
                lock(true);
            }
            return;
        }
        running.current = true;
        if (a.op !== "status") {
            lock(true);
            notify("");
        }
        try {
            const playing = currentGame();
            const v = await controls({ ...a, playing });
            status(v);
            if (a.op === "resume" || a.op === "continue")
                void refresh();
            if (v.phase === "idle" && a.op !== "status")
                notify("No live game session. Check the Steam launch option.");
            if (a.op === "change" && v.phase !== "idle")
                notify(v.message);
            say("");
        }
        catch {
            say("Bridge unavailable. Reopen Decky to reconnect.");
        }
        finally {
            running.current = false;
            lock(false);
            const next = pending.current;
            pending.current = null;
            if (next)
                void send(next);
        }
    }
    SP_REACT.useEffect(() => {
        void refresh();
        void send({ op: "status" });
        let last = currentGame();
        const timer = setInterval(() => {
            const id = currentGame();
            if (last !== id) {
                last = id;
                void refresh();
            }
            void send({ op: "status" });
        }, 2300);
        return () => clearInterval(timer);
    }, []);
    const dispatch = (a) => send({ session: s.session, game: s.game, ...a });
    const active = s.phase === "active", idle = s.phase === "idle";
    const items = s.items || [], groups = [...new Set(items.map(m => m.group))];
    const who = account();
    const missing = (r?.games || []).filter(g => snapshot && owner === who && remember(who, g.id) && disk(snapshot, g.id) === "default");
    const matches = (r?.games || []).filter(g => g.name.toLowerCase().includes(query.toLowerCase().trim()) || String(g.id) === query.trim());
    SP_REACT.useEffect(() => { if (s.session)
        void refresh(); }, [s.session]);
    const controlled = s.phase !== "other" && !!s.session && s.phase !== "window" && s.phase !== "signin";
    const heading = active ? "Trainer active" : s.phase === "ready" ? "Trainer ready" : idle ? (r?.native ? "Last launch · Native Linux" : !r ? "Checking setup…" : r.old ? "Sign-in still running" : r.skipped ? "Last launch skipped Wand" : r.ready ? "Ready for Steam" : "Setup required") : s.message;
    if (s.phase === "linux")
        return SP_JSX.jsx(NativePanel, { s: s, busy: busy, send: dispatch }, s.session);
    return SP_JSX.jsx(SP_JSX.Fragment, { children: !setup ? SP_JSX.jsx(DFL.PanelSection, { title: "Wand Bridge", children: SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx("div", { children: err || "Checking installation…" }) }) }) : setup.phase !== "done" ? SP_JSX.jsxs(DFL.PanelSection, { title: "Set up Wand", children: [SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx("div", { style: { padding: "8px 0", lineHeight: 1.4 }, children: setup.phase === "running" ? SP_JSX.jsxs(SP_JSX.Fragment, { children: [SP_JSX.jsx(SetupProgress, { state: setup }), err && SP_JSX.jsx("div", { children: err })] }) : SP_JSX.jsxs(SP_JSX.Fragment, { children: [SP_JSX.jsx("div", { style: { fontWeight: 600, fontSize: 17 }, children: setup.phase === "error" ? "Setup paused" : "Install on this Deck" }), SP_JSX.jsx("div", { style: { fontSize: 14, marginTop: 6 }, children: err || setup.message }), SP_JSX.jsx("div", { style: { fontSize: 13, marginTop: 8 }, children: "Setup checks for the tested version.dll before downloading anything. Place your authorized x64 Windows ISO, install.wim, install.esd or version.dll in Downloads/WandBridge. Existing test profiles are checked automatically. Allow 9 GB free for GE-Proton, .NET, DWriteCore and Wand." })] }) }) }), setup.phase !== "running" && SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", disabled: installing, onClick: () => void install(), description: "Close games first. Proceed only if you accept Wand and Microsoft\u2019s terms. Download links and details are in README.md.", children: installing ? "Starting…" : setup.phase === "error" ? "Retry installation" : "Check files & install Wand" }) })] }) : SP_JSX.jsxs(SP_JSX.Fragment, { children: [idle && r?.old && SP_JSX.jsx(DFL.PanelSection, { title: "Session recovery", children: SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", disabled: busy, description: "Closes only the legacy standalone sign-in service. A game already launched without Wand stays open.", onClick: async () => { lock(true); try {
                                const ok = await closeOldSignin();
                                await refresh();
                                if (!ok)
                                    say("Could not confirm release. Check for a running Wand session.");
                            }
                            catch {
                                say("Could not close the old sign-in service.");
                            }
                            finally {
                                lock(false);
                            } }, children: "Close old Wand sign-in" }) }) }), idle && r?.component && !r.old && !r.native && SP_JSX.jsx(DFL.PanelSection, { title: "First launch", children: r.signin ? SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx("div", { children: "Launch an enabled Windows game. Sign in when Wand appears, then come back here. Keep both apps open." }) }) :
                        SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", disabled: installing, description: "Opens Wand with your game. Enables the local debugging port during sign-in and play. Other local apps can access it. Use only trusted software.", onClick: async () => { working(true); try {
                                    await prepareSignin();
                                    await refresh();
                                }
                                catch {
                                    say("Could not prepare sign-in.");
                                }
                                finally {
                                    working(false);
                                } }, children: "Sign in on next game launch" }) }) }), s.phase === "signin" && SP_JSX.jsxs(DFL.PanelSection, { title: "Wand sign-in", children: [SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", disabled: busy, description: "Close Quick Access to see Wand. If needed, use Steam\u2019s window switcher.", onClick: async () => { try {
                                    await showClient(true);
                                }
                                catch {
                                    say("Could not request focus.");
                                } }, children: "Bring Wand to front" }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", disabled: busy, description: "Wait until your Wand library appears. Steam + X opens the keyboard. This hides Wand and connects Decky without closing either app.", onClick: () => dispatch({ op: "continue" }), children: "I\u2019m signed in \u00B7 Continue playing" }) })] }), SP_JSX.jsxs(DFL.PanelSection, { title: "Wand Bridge", children: [SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsxs("div", { style: { width: "100%", boxSizing: "border-box", background: "#172633", borderLeft: "3px solid " + (active ? "#80e4c2" : "#69bcf2"), padding: "11px 12px", borderRadius: 4 }, children: [SP_JSX.jsx("div", { style: { fontSize: 12, fontWeight: 600, color: active ? "#80e4c2" : "#99d6ff" }, children: heading }), s.game && SP_JSX.jsx("div", { style: { fontWeight: 600, fontSize: 16, marginTop: 4 }, children: s.game }), SP_JSX.jsx("div", { style: { fontSize: 13, marginTop: 5, lineHeight: 1.4 }, children: err || (r && (!r.ready || idle && r.skipped) ? r.status : active ? note || items.length + " controls · " + items.filter(m => m.checked).length + " switches on" : idle && note ? note : idle && r?.window ? "Private mode keeps the control port off. Choose sign-in above for a single launch." : idle ? r?.status || "Enable a game below and launch it from Steam." : s.phase === "ready" ? items.length + " controls · Starts your Wand playtime." : "Single-player games only.") })] }) }), controlled && r && SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ToggleField, { label: "Show Wand window", checked: r.visible, description: "Changes this session immediately. Close Quick Access to see Wand. Decky controls stay connected.", onChange: async (enabled) => { try {
                                    const visible = await showClient(enabled);
                                    show({ ...r, visible });
                                }
                                catch {
                                    say("Could not switch the Wand window.");
                                } } }) }), s.phase === "timeout" && s.retry && SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", disabled: busy, onClick: () => dispatch({ op: s.retry }), children: s.retry === "start" ? "Retry Start Trainer" : "Stop Trainer" }) }), s.phase === "free" && SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", disabled: busy, description: "Continue with Wand\u2019s free account limits.", onClick: () => dispatch({ op: "select", game: "free-offer" }), children: "Skip for now" }) }), s.phase === "choose" && s.choices?.map(game => SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsxs(DFL.ButtonItem, { layout: "below", disabled: busy, onClick: () => dispatch({ op: "select", game }), children: ["Open ", game] }) }, game)), s.phase === "ready" && SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", disabled: busy, onClick: () => dispatch({ op: "start" }), children: "Start Trainer" }) }), active && SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", disabled: busy, onClick: () => dispatch({ op: "stop" }), children: "Stop Trainer" }) })] }), active && SP_JSX.jsx(DFL.PanelSection, { title: "Trainer controls", children: groups.map(g => SP_JSX.jsxs(SP_REACT.Fragment, { children: [SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", onClick: () => expand(group === g ? "" : g), children: (group === g ? "−  " : "+  ") + g + "   ·   " + items.filter(m => m.group === g).length }) }), group === g && items.filter(m => m.group === g).map(m => SP_JSX.jsx(ModRow, { m: m, busy: busy, send: dispatch }, s.session + ":" + m.id + ":" + m.name))] }, g)) }), r && SP_JSX.jsxs(DFL.PanelSection, { title: "Setup", children: [idle && r.desktop.installed && SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", description: desktopError || "Optional cleanup. Your profile stays intact.", onClick: async () => { try {
                                    await desktopMenu(false);
                                    await refresh();
                                }
                                catch {
                                    desktopMessage("Could not remove menu entry.");
                                } }, children: "Remove old desktop menu entry" }) }), !r.component && SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", disabled: installing, description: "Close games. Put authorized x64 Windows.iso or install.wim in Downloads/WandBridge. Only version.dll build 10.0.26100.1150 with the tested hash works. Allow extra space equal to the ISO plus 2 GB.", onClick: async () => {
                                    working(true);
                                    try {
                                        const result = await checkComponent();
                                        await refresh();
                                        if (result !== "installed")
                                            say(result === "busy" ? "Close the game first." : result === "multiple" ? "Keep one ISO in Downloads/WandBridge." : result === "space" ? "Free extra space equal to the ISO plus 2 GB." : result === "reader" ? "7-Zip unavailable. Use the verified DLL." : result === "media" ? "Cannot read Windows media. Check the image or supply install.wim." : result === "missing" ? "File missing from Downloads/WandBridge." : result === "unrecognized" ? "Unsupported Windows file. Check the build in README." : "Profile file unknown. No replacement made.");
                                    }
                                    catch {
                                        say("Could not check the Windows file.");
                                    }
                                    finally {
                                        working(false);
                                    }
                                }, children: installing ? "Checking files…" : "Check Windows files" }) }), s.phase === "window" && (s.canResume ?
                            SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", disabled: busy, description: "Reopens only Wand and remembers Decky controls for future games. Enables the local debugging port during play.", onClick: () => dispatch({ op: "resume" }), children: "Use Decky controls now" }) }) :
                            SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx("div", { children: "Sign in privately in Wand. Once your library loads, exit only Wand from its menu. Keep the game open. Return here to use Decky controls." }) })), idle && SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ToggleField, { label: "Private window only", checked: r.window, description: "On keeps the local debugging port off. Turning this off enables that port during games.", onChange: async (enabled) => { try {
                                    const window = await setWindow(enabled);
                                    show({ ...r, window });
                                    void refresh();
                                }
                                catch {
                                    say("Could not save window preference.");
                                } } }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", onClick: () => { browse(!library); if (!library) {
                                    setPage(0);
                                    void refresh();
                                } }, children: library ? "Hide games" : "Manage games · " + r.games.length }) }), library && SP_JSX.jsxs(SP_JSX.Fragment, { children: [SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", onClick: () => void verify(), description: snapshot && account() === owner ? r.games.filter(g => disk(snapshot, g.id) === "bridge").length + " of " + r.games.length + " games have the saved command. Switches show live settings. Wait for Verified before playing." : checked ? "Cannot verify this account’s saved options. Recheck after Steam finishes loading." : "Checking saved launch options for this Steam account…", children: "Recheck saved options" }) }), missing.length > 0 && SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsxs(DFL.ButtonItem, { layout: "below", description: "Check the live setting and repair only titles you want enabled.", onClick: () => { search(String(missing[0].id)); setPage(0); }, children: ["Review missing commands \u00B7 ", missing.length] }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.TextField, { label: "Search installed titles", value: query, description: "Switches apply immediately. Trusted single-player games only. Separate profiles may show different saves.", onChange: e => { search(e.target.value); setPage(0); } }) }), page > 0 && SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", onClick: () => setPage(page - 1), children: "Previous page" }) }), matches.slice(page * 12, page * 12 + 12).map(g => SP_JSX.jsx(Entry, { g: g, nativeId: r.native, ready: r.ready, saved: disk(account() === owner ? snapshot : null, g.id), verify: verify }, owner + "-" + g.id)), matches.length > (page + 1) * 12 && SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", onClick: () => setPage(page + 1), children: "Next page" }) }), !matches.length && SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx("div", { children: "No matching installations" }) })] })] })] }) });
}
var index = definePlugin(() => ({ name: "Wand Bridge", content: SP_JSX.jsx(Panel, {}), icon: SP_JSX.jsx("svg", { viewBox: "0 0 24 24", width: "1em", height: "1em", stroke: "currentColor", fill: "none", strokeWidth: "2", children: SP_JSX.jsx("path", { d: "M3 19 15 7l2 2L5 21zM11 11l2 2M6 2v6M3 5h6M19 13v8M15 17h8M20 1v5M18 3h5" }) }) }));

export { index as default };
