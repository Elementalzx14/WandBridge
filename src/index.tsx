import {definePlugin,callable} from "@decky/api";
import {PanelSection,PanelSectionRow,ButtonItem,ToggleField,TextField} from "@decky/ui";
import {useState,useEffect,useRef,Fragment} from "react";
import {setupStep,duration,observe,switchOn,account,classify,currentGame,describe,disk,save,remember,Disk,Game,Snapshot} from "./options";
const savedOptions=callable<[number],Snapshot>("saved_options");
const checkComponent=callable<[],string>('check_component');
const showClient=callable<[boolean],boolean>("show_client");
const prepareSignin=callable<[],boolean>("prepare_signin");
const desktopMenu=callable<[boolean],boolean>("desktop_menu");
const closeOldSignin=callable<[],boolean>("close_old_signin");
type Result={native?:number;old:boolean;skipped:boolean;signin:boolean;desktop:{installed:boolean,message:string},visible:boolean,component:boolean,window:boolean,games:Game[],linked:boolean,ready:boolean,status:string};
type SetupState={phase:"new"|"running"|"error"|"done",percent:number,message:string,elapsed?:number,quiet?:number,detail?:string};
const setupState=callable<[],SetupState>("install_state");
const installWand=callable<[],SetupState>("install_wand");

const scan=callable<[],Result>("scan");
function Entry({g,nativeId,ready,saved,verify}:{g:Game,nativeId?:number,ready:boolean,saved:Disk,verify:()=>Promise<Snapshot>}){
  const [opts,set]=useState<string>();
  const saving=useRef(false);
  const [error,say]=useState("");
  const [writing,working]=useState(false);
  const [target,goal]=useState<Disk>();
  const latest=useRef<string|undefined>(undefined);

  const [refreshDetails,refresh]=useState(0);
  useEffect(()=>{
    try{
      const stop=observe(g.id,value=>{latest.current=value;set(value)});
      return ()=>{latest.current=undefined;stop()};
    }catch{latest.current=undefined;set(undefined);say("Steam app details unavailable")}
  },[g.id,refreshDetails]);
  const live=classify(g,opts);
  const on=switchOn(live);
  const blocked=[saved,live].some(v=>v==="custom"||v==="unknown");
  const verified=live==="bridge"&&saved==="bridge";
  const wanted=remember(account(),g.id);
  const lost=wanted&&live==="default"&&saved==="default";
  const mismatch=live!==saved||live==="legacy"||lost;
  useEffect(()=>{if(verified)remember(account(),g.id,true)},[verified,g.id]);
  const pending=!!target&&(live!==target||saved!==target);
  useEffect(()=>{
    if(writing||!target||pending)return;
    goal(undefined);say("");
  },[target,pending,writing]);
  useEffect(()=>{
    if(!writing&&!pending&&live===saved)return;
    if(blocked)return;
    const timer=setInterval(()=>refresh(i=>i+1),writing?2500:10000);
    return ()=>clearInterval(timer);
  },[writing,pending,live,saved,blocked]);
  const read=()=>latest.current;
  async function change(enable:boolean){
    if(saving.current||opts===undefined||blocked||(enable&&!ready))return;
    saving.current=true;working(true);say("");goal(enable?"bridge":"default");
    try{
      const who=account();
      const message=await save(g,enable,opts,who,read,verify,v=>{
        SteamClient.Apps.SetAppLaunchOptions(g.id,v);
        if(!enable)remember(who,g.id,false);
      });
      say(message);
      if(message)refresh(i=>i+1);
    }catch{say("Steam did not confirm the change. Recheck before launch.")}
    finally{saving.current=false;working(false)}
  }
  const label=writing?"Saving and checking Steam…":live!==saved?describe(live,saved):pending&&error?"Steam did not apply the change. Recheck this game.":error&&!target?error:lost?"Previously selected · Steam command missing":describe(live,saved);
  return <>
    <PanelSectionRow><ToggleField label={g.name} checked={on} disabled={writing||blocked||(!ready&&!on)}
      description={nativeId===g.id?"Last launch used native Linux · "+label:label} onChange={enable=>void change(enable)}/></PanelSectionRow>
    {!writing&&!blocked&&(mismatch||pending)&&<>
      <PanelSectionRow><ButtonItem layout="below" onClick={()=>{refresh(i=>i+1);say("");void verify()}}>Recheck this game</ButtonItem></PanelSectionRow>
      {ready&&!verified&&<PanelSectionRow><ButtonItem layout="below" onClick={()=>void change(true)}>Repair launch option</ButtonItem></PanelSectionRow>}
      {lost&&<PanelSectionRow><ButtonItem layout="below" onClick={()=>{remember(account(),g.id,false);goal(undefined);say("");void verify()}}>Keep disabled</ButtonItem></PanelSectionRow>}
      {(on||saved==="bridge"||saved==="legacy")&&<PanelSectionRow><ButtonItem layout="below" onClick={()=>void change(false)}>Remove bridge option</ButtonItem></PanelSectionRow>}
    </>}
  </>;
}

type Mod={id:number;name:string;kind:string;group:string;disabled:boolean;checked:boolean;value:string;min:string|null;max:string|null;verb:string};
type Status={canResume?:boolean;retry?:"start"|"stop";phase:string;message:string;game?:string;app?:string;session?:string;items?:Mod[];choices?:string[]};
type Action={op:string;playing?:number;game?:string;id?:number;kind?:string;name?:string;value?:number|boolean;confirm?:boolean;session?:string};
const controls=callable<[Action],Status>("controls");
const setWindow=callable<[boolean],boolean>("set_window");

function ModRow({m,busy,send}:{m:Mod;busy:boolean;send:(a:Action)=>void}){
  const [confirm,ask]=useState(false);
  const [draft,edit]=useState<string>();
  const action={op:"change",id:m.id,name:m.name,kind:m.kind};
  const disabled=m.disabled||busy;
  if(m.kind==="toggle")return <PanelSectionRow><ToggleField label={m.name} checked={m.checked}
    disabled={disabled} onChange={value=>send({...action,value})}/></PanelSectionRow>;
  const numeric=m.kind==="number"||m.kind==="slider";
  if(!numeric&&m.kind!=="button")return <PanelSectionRow><div>{m.name} · Use window mode</div></PanelSectionRow>;
  const value=draft??m.value;
  const n=Number(value);
  const valid=!numeric||(value.trim()!==""&&Number.isFinite(n)&&(m.min==null||n>=Number(m.min))&&(m.max==null||n<=Number(m.max)));
  const verb=m.kind==="slider"?"Set":m.verb;
  return <>
    {numeric&&<PanelSectionRow><TextField label={m.name} value={value} disabled={disabled||confirm}
       description={m.min!=null&&m.max!=null?"Range "+m.min+" – "+m.max:undefined}
       onChange={e=>edit(e.target.value)}/></PanelSectionRow>}
    <PanelSectionRow><ButtonItem layout="below" disabled={disabled||!valid}
      description={confirm?"May change save data. Confirm only in a single-player session.":!valid?"Enter a value in range.":undefined}
      onClick={()=>{
        if(!confirm){ask(true);return}
        ask(false);send({...action,confirm:true,value:numeric?n:undefined});edit(undefined);
      }}>{confirm?"Confirm · ":""}{numeric?verb+" "+value+" · "+m.name:m.name}</ButtonItem></PanelSectionRow>
    {confirm&&<PanelSectionRow><ButtonItem layout="below" onClick={()=>ask(false)}>Cancel</ButtonItem></PanelSectionRow>}
  </>;
}

function NativePanel({s,busy,send}:{s:Status,busy:boolean,send:(a:Action)=>void}){
  const [choice,choose]=useState<{name:string,value:boolean}>();
  const pending=s.items?.find(m=>m.name===choice?.name&&m.checked!==choice?.value);
  return <PanelSection title="Native Linux controls">
    <PanelSectionRow><div>{s.message}</div></PanelSectionRow>
    {s.items?.map(m=><PanelSectionRow key={m.name}><ToggleField label={m.name} checked={m.checked}
      disabled={busy||!!pending} onChange={value=>choose({name:m.name,value})}/></PanelSectionRow>)}
    {pending&&choice&&<>
      <PanelSectionRow><ButtonItem layout="below" disabled={busy} description="Only confirm in a trusted single-player game. Changes may affect saves."
        onClick={()=>{choose(undefined);if(String(currentGame())===s.app)send({op:"change",name:choice.name,value:choice.value,confirm:true})}}>
        {choice.value?"Enable ":"Disable "}{choice.name}</ButtonItem></PanelSectionRow>
      <PanelSectionRow><ButtonItem layout="below" onClick={()=>choose(undefined)}>Cancel</ButtonItem></PanelSectionRow>
    </>}
  </PanelSection>
}

function SetupProgress({state}:{state:SetupState}){
  const {step,title}=setupStep(state.percent);
  const quiet=state.quiet??0;
  return <div style={{padding:"4px 0",lineHeight:1.4}}>
    <div style={{display:"flex",justifyContent:"space-between",fontSize:13,color:"#b5d7f4"}}>
      <span>Step {step} of 6</span><span>{duration(state.elapsed??0)} elapsed</span>
    </div>
    <div style={{display:"flex",gap:4,margin:"9px 0 12px"}}>{[1,2,3,4,5,6].map(i=>
      <div key={i} style={{height:5,flex:1,borderRadius:3,background:i<step?"#65d2b3":i===step?"#70bfff":"#425565"}}/>)}</div>
    <div style={{fontSize:17,fontWeight:600}}>{title}</div>
    <div style={{fontSize:14,marginTop:5}}>{state.message}</div>
    {state.detail&&<div style={{fontSize:13,marginTop:4}}>{state.detail}</div>}
    <div style={{fontSize:13,color:"#bfd4e4",marginTop:9}}>Last update {quiet<3?"just now":duration(quiet)+" ago"}</div>
    <div style={{fontSize:13,marginTop:8}}>{step===4?"The .NET installers can run silently for several minutes. ":""}You can close this menu. Keep Steam running and the Deck awake.</div>
  </div>
}

function Panel(){
  const [r,show]=useState<Result>();
  const [s,status]=useState<Status>({phase:"idle",message:""});
  const [err,say]=useState("");
  const [busy,lock]=useState(false);
  const [group,expand]=useState("");
  const [setup,progress]=useState<SetupState>();
  const [desktopError,desktopMessage]=useState("");
  const [installing,working]=useState(false);

  async function install(){
    if(installing||setup?.phase==="running")return;
    working(true);
    try{progress(await installWand());say("")}
    catch{say("Could not start setup. Reopen Decky and retry.")}
    finally{working(false)}
  }
  useEffect(()=>{
    let alive=true;
    async function tick(){
      try{
        const state=await setupState();
        if(!alive)return;
        progress(state);
        if(state.phase==="done")await refresh();
      }catch{if(alive)say("Setup unavailable. Reopen Decky.")}
    }
    if(!setup)void tick();
    if(setup?.phase==="done")void refresh();
    const id=setup?.phase==="running"?setInterval(()=>void tick(),2200):undefined;
    return ()=>{alive=false;clearInterval(id)};
  },[setup?.phase]);
  const [query,search]=useState("");
  const [page,setPage]=useState(0);
  const [library,browse]=useState(false);
  const [checked,didCheck]=useState(false);
  const [snapshot,setSnapshot]=useState<Snapshot>(null);
  const [owner,setOwner]=useState(0);
  const revision=useRef(0);
  async function verify(){
    const who=account(),rev=++revision.current;
    const data=who?await savedOptions(who).catch(()=>null):null;
    if(account()!==who)return null;
    if(rev===revision.current){setOwner(who);setSnapshot(data);didCheck(true)}
    return data;
  }
  useEffect(()=>{
    if(!library)return;
    void verify();
    const id=setInterval(()=>void verify(),3500);
    return ()=>clearInterval(id);
  },[library]);
  const [note,notify]=useState("");
  const running=useRef(false), pending=useRef<Action|null>(null);
  async function refresh(){
    try {show(await scan());say("")}catch{say("Cannot read the Deck library. Check backend logs.")}
  }
  async function send(a:Action){
    if(running.current){
      if(a.op!=="status"&&!pending.current){pending.current=a;lock(true)}
      return;
    }
    running.current=true;
    if(a.op!=="status"){lock(true);notify("")}
    try{
      const playing=currentGame();
      const v=await controls({...a,playing});
      status(v);
      if(a.op==="resume"||a.op==="continue")void refresh();
      if(v.phase==="idle"&&a.op!=="status")notify("No live game session. Check the Steam launch option.");
      if(a.op==="change"&&v.phase!=="idle")notify(v.message);
      say("");
    }catch{say("Bridge unavailable. Reopen Decky to reconnect.")}
    finally{
      running.current=false;lock(false);
      const next=pending.current;pending.current=null;if(next)void send(next);
    }
  }
  useEffect(()=>{
    void refresh();void send({op:"status"});
    let last=currentGame();
    const timer=setInterval(()=>{
      const id=currentGame();
      if(last!==id){last=id;void refresh()}
      void send({op:"status"});
    },2300);
    return ()=>clearInterval(timer);
  },[]);
  const dispatch=(a:Action)=>send({session:s.session,game:s.game,...a});
  const active=s.phase==="active",idle=s.phase==="idle";
  const items=s.items||[],groups=[...new Set(items.map(m=>m.group))];
  const who=account();
  const missing=(r?.games||[]).filter(g=>snapshot&&owner===who&&remember(who,g.id)&&disk(snapshot,g.id)==="default");
  const matches=(r?.games||[]).filter(g=>g.name.toLowerCase().includes(query.toLowerCase().trim())||String(g.id)===query.trim());
  useEffect(()=>{if(s.session)void refresh()},[s.session]);
  const controlled=s.phase!=="other"&&!!s.session&&s.phase!=="window"&&s.phase!=="signin";
  const heading=active?"Trainer active":s.phase==="ready"?"Trainer ready":idle?(r?.native?"Last launch · Native Linux":!r?"Checking setup…":r.old?"Sign-in still running":r.skipped?"Last launch skipped Wand":r.ready?"Ready for Steam":"Setup required"):s.message;
  if(s.phase==="linux")return <NativePanel key={s.session} s={s} busy={busy} send={dispatch}/>;
  return <>
    {!setup?<PanelSection title="Wand Bridge"><PanelSectionRow><div>{err||"Checking installation…"}</div></PanelSectionRow></PanelSection>:setup.phase!=="done"?<PanelSection title="Set up Wand">
      <PanelSectionRow><div style={{padding:"8px 0",lineHeight:1.4}}>
        {setup.phase==="running"?<><SetupProgress state={setup}/>{err&&<div>{err}</div>}</>:<>
          <div style={{fontWeight:600,fontSize:17}}>{setup.phase==="error"?"Setup paused":"Install on this Deck"}</div>
          <div style={{fontSize:14,marginTop:6}}>{err||setup.message}</div>
          <div style={{fontSize:13,marginTop:8}}>Setup checks for the tested version.dll before downloading anything. Place your authorized x64 Windows ISO, install.wim, install.esd or version.dll in Downloads/WandBridge. Existing test profiles are checked automatically. Allow 9 GB free for GE-Proton, .NET, DWriteCore and Wand.</div>
        </>}
      </div></PanelSectionRow>
      {setup.phase!=="running"&&<PanelSectionRow><ButtonItem layout="below" disabled={installing} onClick={()=>void install()}
        description="Close games first. Proceed only if you accept Wand and Microsoft’s terms. Download links and details are in README.md.">
        {installing?"Starting…":setup.phase==="error"?"Retry installation":"Check files & install Wand"}
      </ButtonItem></PanelSectionRow>}
    </PanelSection>:<>
    {idle&&r?.old&&<PanelSection title="Session recovery">
      <PanelSectionRow><ButtonItem layout="below" disabled={busy}
        description="Closes only the legacy standalone sign-in service. A game already launched without Wand stays open."
        onClick={async()=>{lock(true);try{const ok=await closeOldSignin();await refresh();if(!ok)say("Could not confirm release. Check for a running Wand session.")}catch{say("Could not close the old sign-in service.")}finally{lock(false)}}}>Close old Wand sign-in</ButtonItem></PanelSectionRow>
    </PanelSection>}
    {idle&&r?.component&&!r.old&&!r.native&&<PanelSection title="First launch">
      {r.signin?<PanelSectionRow><div>Launch an enabled Windows game. Sign in when Wand appears, then come back here. Keep both apps open.</div></PanelSectionRow>:
      <PanelSectionRow><ButtonItem layout="below" disabled={installing}
        description="Opens Wand with your game. Enables the local debugging port during sign-in and play. Other local apps can access it. Use only trusted software."
        onClick={async()=>{working(true);try{await prepareSignin();await refresh()}catch{say("Could not prepare sign-in.")}finally{working(false)}}}>Sign in on next game launch</ButtonItem></PanelSectionRow>}
    </PanelSection>}
    {s.phase==="signin"&&<PanelSection title="Wand sign-in">
      <PanelSectionRow><ButtonItem layout="below" disabled={busy}
        description="Close Quick Access to see Wand. If needed, use Steam’s window switcher."
        onClick={async()=>{try{await showClient(true)}catch{say("Could not request focus.")}}}>Bring Wand to front</ButtonItem></PanelSectionRow>
      <PanelSectionRow><ButtonItem layout="below" disabled={busy}
        description="Wait until your Wand library appears. Steam + X opens the keyboard. This hides Wand and connects Decky without closing either app."
        onClick={()=>dispatch({op:"continue"})}>I’m signed in · Continue playing</ButtonItem></PanelSectionRow>
    </PanelSection>}
    <PanelSection title="Wand Bridge">
      <PanelSectionRow><div style={{width:"100%",boxSizing:"border-box",background:"#172633",borderLeft:"3px solid "+(active?"#80e4c2":"#69bcf2"),padding:"11px 12px",borderRadius:4}}>
        <div style={{fontSize:12,fontWeight:600,color:active?"#80e4c2":"#99d6ff"}}>{heading}</div>
        {s.game&&<div style={{fontWeight:600,fontSize:16,marginTop:4}}>{s.game}</div>}
        <div style={{fontSize:13,marginTop:5,lineHeight:1.4}}>
          {err||(r&&(!r.ready||idle&&r.skipped)?r.status:active?note||items.length+" controls · "+items.filter(m=>m.checked).length+" switches on":idle&&note?note:idle&&r?.window?"Private mode keeps the control port off. Choose sign-in above for a single launch.":idle?r?.status||"Enable a game below and launch it from Steam.":s.phase==="ready"?items.length+" controls · Starts your Wand playtime.":"Single-player games only.")}
        </div>
      </div></PanelSectionRow>
      {controlled&&r&&<PanelSectionRow><ToggleField label="Show Wand window" checked={r.visible}
        description="Changes this session immediately. Close Quick Access to see Wand. Decky controls stay connected."
        onChange={async enabled=>{try{const visible=await showClient(enabled);show({...r,visible})}catch{say("Could not switch the Wand window.")}}}/></PanelSectionRow>}
      {s.phase==="timeout"&&s.retry&&<PanelSectionRow><ButtonItem layout="below" disabled={busy}
        onClick={()=>dispatch({op:s.retry!})}>{s.retry==="start"?"Retry Start Trainer":"Stop Trainer"}</ButtonItem></PanelSectionRow>}
      {s.phase==="free"&&<PanelSectionRow><ButtonItem layout="below" disabled={busy}
        description="Continue with Wand’s free account limits." onClick={()=>dispatch({op:"select",game:"free-offer"})}>Skip for now</ButtonItem></PanelSectionRow>}
      {s.phase==="choose"&&s.choices?.map(game=><PanelSectionRow key={game}><ButtonItem layout="below" disabled={busy}
        onClick={()=>dispatch({op:"select",game})}>Open {game}</ButtonItem></PanelSectionRow>)}
      {s.phase==="ready"&&<PanelSectionRow><ButtonItem layout="below" disabled={busy} onClick={()=>dispatch({op:"start"})}>Start Trainer</ButtonItem></PanelSectionRow>}
      {active&&<PanelSectionRow><ButtonItem layout="below" disabled={busy} onClick={()=>dispatch({op:"stop"})}>Stop Trainer</ButtonItem></PanelSectionRow>}
    </PanelSection>
    {active&&<PanelSection title="Trainer controls">{groups.map(g=><Fragment key={g}>
      <PanelSectionRow><ButtonItem layout="below" onClick={()=>expand(group===g?"":g)}>
        {(group===g?"−  ":"+  ")+g+"   ·   "+items.filter(m=>m.group===g).length}</ButtonItem></PanelSectionRow>
      {group===g&&items.filter(m=>m.group===g).map(m=><ModRow key={s.session+":"+m.id+":"+m.name} m={m} busy={busy} send={dispatch}/>)}
    </Fragment>)}</PanelSection>}
    {r&&<PanelSection title="Setup">
      {idle&&r.desktop.installed&&<PanelSectionRow><ButtonItem layout="below"
        description={desktopError||"Optional cleanup. Your profile stays intact."}
        onClick={async()=>{try{await desktopMenu(false);await refresh()}catch{desktopMessage("Could not remove menu entry.")}}}>Remove old desktop menu entry</ButtonItem></PanelSectionRow>}
      {!r.component&&<PanelSectionRow><ButtonItem layout="below" disabled={installing}
        description="Close games. Put authorized x64 Windows.iso or install.wim in Downloads/WandBridge. Only version.dll build 10.0.26100.1150 with the tested hash works. Allow extra space equal to the ISO plus 2 GB."
        onClick={async()=>{
          working(true);
          try{
            const result=await checkComponent();
            await refresh();
            if(result!=="installed")say(result==="busy"?"Close the game first.":result==="multiple"?"Keep one ISO in Downloads/WandBridge.":result==="space"?"Free extra space equal to the ISO plus 2 GB.":result==="reader"?"7-Zip unavailable. Use the verified DLL.":result==="media"?"Cannot read Windows media. Check the image or supply install.wim.":result==="missing"?"File missing from Downloads/WandBridge.":result==="unrecognized"?"Unsupported Windows file. Check the build in README.":"Profile file unknown. No replacement made.")
          }catch{say("Could not check the Windows file.")}
          finally{working(false)}
        }}>{installing?"Checking files…":"Check Windows files"}</ButtonItem></PanelSectionRow>}
      {s.phase==="window"&&(s.canResume?
        <PanelSectionRow><ButtonItem layout="below" disabled={busy}
          description="Reopens only Wand and remembers Decky controls for future games. Enables the local debugging port during play."
          onClick={()=>dispatch({op:"resume"})}>Use Decky controls now</ButtonItem></PanelSectionRow>:
        <PanelSectionRow><div>Sign in privately in Wand. Once your library loads, exit only Wand from its menu. Keep the game open. Return here to use Decky controls.</div></PanelSectionRow>)}
      {idle&&<PanelSectionRow><ToggleField label="Private window only" checked={r.window}
        description="On keeps the local debugging port off. Turning this off enables that port during games."
        onChange={async enabled=>{try{const window=await setWindow(enabled);show({...r,window});void refresh()}catch{say("Could not save window preference.")}}}/></PanelSectionRow>}
      <PanelSectionRow><ButtonItem layout="below" onClick={()=>{browse(!library);if(!library){setPage(0);void refresh()}}}>{library?"Hide games":"Manage games · "+r.games.length}</ButtonItem></PanelSectionRow>
      {library&&<>
        <PanelSectionRow><ButtonItem layout="below" onClick={()=>void verify()}
          description={snapshot&&account()===owner?r.games.filter(g=>disk(snapshot,g.id)==="bridge").length+" of "+r.games.length+" games have the saved command. Switches show live settings. Wait for Verified before playing.":checked?"Cannot verify this account’s saved options. Recheck after Steam finishes loading.":"Checking saved launch options for this Steam account…"}>Recheck saved options</ButtonItem></PanelSectionRow>
        {missing.length>0&&<PanelSectionRow><ButtonItem layout="below" description="Check the live setting and repair only titles you want enabled." onClick={()=>{search(String(missing[0].id));setPage(0)}}>Review missing commands · {missing.length}</ButtonItem></PanelSectionRow>}
        <PanelSectionRow><TextField label="Search installed titles" value={query} description="Switches apply immediately. Trusted single-player games only. Separate profiles may show different saves." onChange={e=>{search(e.target.value);setPage(0)}}/></PanelSectionRow>
        {page>0&&<PanelSectionRow><ButtonItem layout="below" onClick={()=>setPage(page-1)}>Previous page</ButtonItem></PanelSectionRow>}
        {matches.slice(page*12,page*12+12).map(g=><Entry key={owner+"-"+g.id} g={g} nativeId={r.native} ready={r.ready} saved={disk(account()===owner?snapshot:null,g.id)} verify={verify}/>)}
        {matches.length>(page+1)*12&&<PanelSectionRow><ButtonItem layout="below" onClick={()=>setPage(page+1)}>Next page</ButtonItem></PanelSectionRow>}
        {!matches.length&&<PanelSectionRow><div>No matching installations</div></PanelSectionRow>}
      </>}
    </PanelSection>}
    </>}
  </>;
}

export default definePlugin(()=>({name:"Wand Bridge",content:<Panel/>,icon:<svg viewBox="0 0 24 24" width="1em" height="1em" stroke="currentColor" fill="none" strokeWidth="2"><path d="M3 19 15 7l2 2L5 21zM11 11l2 2M6 2v6M3 5h6M19 13v8M15 17h8M20 1v5M18 3h5"/></svg>}));
