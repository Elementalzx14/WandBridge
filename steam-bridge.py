#!/usr/bin/env python3
"""Per-game Steam launch option for this Deck. Never parse or eval a shell string."""
from pathlib import Path
import os, sys, subprocess, time, fcntl, shutil, tempfile, hashlib

from library import BASE as base, STEAM, wand_app, native_launch
CODE=Path(__file__).resolve().parent
import runtime as rt
import guard
seed=base/"ge"
def report(text):
    try:
        (base/"bridge-status.txt").write_text(time.strftime("%H:%M  ")+text)
    except OSError: pass

def locate(argv):
    for i,arg in enumerate(argv[:-1]):
        p=Path(arg)
        if p.name!="proton" or not p.is_absolute() or argv[i+1] not in ("waitforexitandrun","run"):
            continue
        if p.is_file() and os.access(p,os.X_OK) and (p.parent/"version").is_file():
            return i
    return None

def environment(tool):
    original=STEAM/"compatibilitytools.d/GE-Proton10-25/proton"
    if tool.resolve()==original.resolve():
        return base
    # Keep Proton migrations away from the signed-in original and Steam's own prefixes.
    root=base/"auto"
    root.mkdir(mode=0o700,exist_ok=True)
    key=hashlib.sha256(os.fsencode(tool.resolve())).hexdigest()[:20]
    dest=root/key
    if not dest.exists():
        report("Preparing Wand for "+tool.parent.name+". First launch may take a minute.")
        tmp=Path(tempfile.mkdtemp(dir=root))
        try:
            subprocess.run(["/usr/bin/cp","-a","--reflink=auto","--",str(seed),str(tmp/"ge")],check=True)
            if not wand_app(tmp/"ge"): raise OSError("Incomplete Wand copy")
            tmp.rename(dest)
        finally:
            if tmp.exists(): shutil.rmtree(tmp)
    return dest


def run_shared(command,prefix):
    # Keep the game and Wand on one X server. Manage only this prefix's Wand window
    # from the Steam host, where xdotool is available outside pressure-vessel.
    child=subprocess.Popen(command)
    xdo='/usr/bin/xdotool'
    if not Path(xdo).is_file():return child.wait()
    def x(*args):
        proc=subprocess.run([xdo,*args],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                            text=True,timeout=1)
        return proc.stdout.strip() if proc.returncode==0 else ''
    def owner(w,name):
        pid=x('getwindowpid',w)
        if not pid.isdecimal():return False
        proc=Path('/proc')/pid
        if name and (proc/'comm').read_text().strip()!=name:return False
        env=(proc/'environ').read_bytes().split(b'\0')
        if not any(a.rstrip(b'/')==b'WINEPREFIX='+bytes(prefix)+b'/pfx' for a in env):return False
        if name=='CrBrowserMain':
            return (proc/'cmdline').read_bytes().split(b'\0')[0].lower().endswith(b'\\wand.exe')
        exe=(proc/'cmdline').read_bytes().split(b'\0')[0].lower().replace(b'\\',b'/')
        return b'/steamapps/common/' in exe and exe.endswith(b'.exe') and not exe.endswith(b'/xalia.exe')
    started=time.monotonic()
    hidden=False
    parked=set()
    raised=set()
    last_request=None
    search_after=0
    show_flag=base/'show-client'
    while child.poll() is None:
        try:
            age=time.monotonic()-started
            if (base/'window-mode').exists() or (base/'signin-next').exists() or (base/'show-client').exists():
                request=show_flag.stat().st_mtime_ns if show_flag.exists() else 0
                if request!=last_request:
                    last_request=request
                    raised.clear()
                    search_after=0
                if parked or (age>=8 and age>=search_after and not raised):
                    search_after=age+.7
                    windows=set(parked)
                    windows.update(x('search','--onlyvisible','--name','^Wand$').splitlines())
                    for w in sorted(windows):
                        if not w.isdecimal() or w in raised:continue
                        if owner(w,'CrBrowserMain'):
                            if w in parked:x('windowmap',w)
                            x('windowraise',w)
                            x('windowactivate',w)
                            raised.add(w)
                        parked.discard(w)
                hidden=False
            elif age>=8:
                raised.clear()
                last_request=None
                for w in x('search','--onlyvisible','--name','^Wand$').splitlines():
                    if not w.isdecimal() or not owner(w,'CrBrowserMain'):continue
                    focused=x('getactivewindow')==w
                    parked.add(w)
                    x('windowunmap',w)
                    hidden=True
                    if focused:
                        for g in reversed(x('search','--onlyvisible','--name','.+').splitlines()):
                            if g.isdecimal() and owner(g,None):
                                x('windowactivate',g)
                                break
        except (OSError,ValueError,subprocess.TimeoutExpired):
            pass
        try:return child.wait(timeout=.35 if hidden or age>45 or age<8 else .12)
        except subprocess.TimeoutExpired:pass
    return child.returncode

def await_controls(game,client,session_id,prefix=None):
    # Wait for a normal exit of the private client and explicit consent for this session.
    last_seen=None
    check_at=0
    while game.poll() is None:
        if prefix is not None and time.monotonic()>=check_at:
            check_at=time.monotonic()+2
            if rt.game_pids(prefix):last_seen=time.monotonic()
            elif last_seen is not None and time.monotonic()-last_seen>=12:
                rt.stop_client(prefix,os.environ['DISPLAY'],session_id)
                return False
        if client.poll() is not None:break
        time.sleep(.5)
    if game.poll() is not None:return False
    closed=base/'private-exited'
    request=base/'resume-controls'
    with tempfile.NamedTemporaryFile(dir=base,delete=False) as f:f.write(session_id.encode())
    Path(f.name).replace(closed)
    try:
        while game.poll() is None:
            try:
                if request.read_text()==session_id:
                    request.unlink()
                    return game.poll() is None
            except FileNotFoundError:pass
            time.sleep(.5)
        return False
    finally:closed.unlink(missing_ok=True)

def acquire(lock,inside):
    # Never delete or replace a lock file. Only the abandoned legacy unit can be retired.
    for attempt in range(21):
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            return True
        except BlockingIOError:
            if not attempt:
                report('Waiting for the previous Wand session to finish.')
                if not inside and guard.legacy(base,CODE):
                    report('Closing the old standalone Wand sign-in service.')
                    guard.release(base,CODE)
            if attempt<20:time.sleep(.4)
    return False

def main():
    original=sys.argv[2:]
    if len(sys.argv)<3:return 2
    expected,*argv=sys.argv[1:]
    if not argv or not expected.isdecimal(): return 2
    def normal(reason):
        report(expected+" - "+reason+" Launching normally.")
        os.execvp(original[0],original)
    if os.getenv("SteamAppId",os.getenv("STEAM_COMPAT_APP_ID"))!=expected:
        normal("Steam ID mismatch.")
    i=locate(argv)
    if i is None:
        if native_launch(expected,argv,STEAM):
            normal("Native Linux executable detected.")
        normal("Unrecognized launch command.")
    tool=Path(argv[i])
    if not wand_app(seed) or not (CODE/"keep-outbox.py").is_file(): normal("Wand setup missing.")
    if not os.environ.get("DISPLAY"):normal("X11 display unavailable.")
    inside=os.environ.pop("WAND_BRIDGE_INNER", "") == expected
    if not inside and shutil.which("systemctl") and subprocess.run(["systemctl","--user","is-active","--quiet","wanddeck-desktop.service"]).returncode==0:
        normal("Desktop Wand is already running.")
    try:
        lock=open(base/"game.lock","a")
        if not acquire(lock,inside):
            lock.close()
            normal("Wand is still busy. Close the other Wand session before playing with controls.")
    except OSError:
        normal("Cannot access the Wand session lock.")
    if not inside:rt.retire_stale(os.environ["DISPLAY"])
    # Run both Proton commands inside Steam's runtime when it supplies a container.
    try:
        session=environment(tool)
    except (OSError,subprocess.CalledProcessError):
        normal("Wand copy failed. Check disk space.")
    prefix=session/"ge"
    app=wand_app(prefix)
    watcher=CODE/"keep-outbox.py"
    if app is None or not watcher.is_file(): normal("Incomplete Wand environment.")
    window=(base/"window-mode").exists()
    if not inside:
        try:rt.rotate_legacy(prefix)
        except OSError:report("Could not preserve capture metadata.")
    shared=not window
    if i>0 and shared and not os.access("/usr/bin/xdotool",os.X_OK):normal("Window helper missing.")
    if not inside:
        (base/'show-client').unlink(missing_ok=True)
    if i>0:
        os.environ["STEAM_COMPAT_DATA_PATH"]=str(prefix)
        os.environ["WAND_BRIDGE_INNER"]=expected
        lock.close()
        command=argv[:i]+["/usr/bin/python3",str(Path(__file__).resolve()),expected]+argv[i:]
        return run_shared(command,prefix)
    try:rt.rotate_legacy(prefix)
    except OSError:report("Could not isolate the legacy profile.")
    os.environ["STEAM_COMPAT_DATA_PATH"]=str(prefix)
    # A bare Proton command has no host wrapper to manage window visibility.
    if not inside:
        os.environ["WAND_BRIDGE_INNER"]=expected
        lock.close()
        return run_shared([sys.executable,str(Path(__file__).resolve()),expected,*argv],prefix)
    game=subprocess.Popen(argv)
    report(expected+" · Waiting for game startup.")
    for _ in range(20):
        if game.poll() is not None:
            report("Game closed before Wand startup.")
            return game.returncode
        time.sleep(.5)
    env=os.environ.copy()
    env["PROTON_USE_XALIA"]="0"
    env["WINEDLLOVERRIDES"]="version=n,b;mscoree=n,b;"+env.get("WINEDLLOVERRIDES","")
    def open_wand(private):
        flags=["--disable-gpu"]
        if not private:
            flags.extend(["--remote-debugging-address=127.0.0.1","--remote-debugging-port=0",
                          "--disable-background-timer-throttling","--disable-renderer-backgrounding"])
        signin=not private and (base/'signin-next').is_file()
        if signin:(base/'show-client').touch(mode=0o600)
        session_id=rt.publish(prefix,expected,private,signin)
        client=subprocess.Popen([sys.executable,str(watcher),str(tool),"run",str(app),*flags],env=dict(env,WAND_BRIDGE_OWNER=session_id),cwd=app.parent,start_new_session=True)
        return session_id,client
    try:
        session_id,client=open_wand(window)
        if window:
            report("Sign in privately in Wand. Exit Wand to switch to Decky controls.")
            if await_controls(game,client,session_id,prefix):
                (base/'show-client').unlink(missing_ok=True)
                session_id,client=open_wand(False)
                window=False
                (base/'window-mode').unlink(missing_ok=True)
    except OSError:
        report("Wand could not open. Game remains running.")
        rt.STATE.unlink(missing_ok=True)
        return game.wait()
    report("Wand window mode." if window else "Open Wand Bridge in Decky to start your trainer.")
    try:
        code=game.wait() if window else rt.wait_game(game,prefix,env["DISPLAY"],session_id)
    finally:
        rt.STATE.unlink(missing_ok=True)
        rt.stop_client(prefix,env["DISPLAY"],session_id)
    if client.poll() is None:
        try:client.wait(timeout=5)
        except subprocess.TimeoutExpired:report("Wand is still closing.")
    lock.close()
    report("Session finished.")
    return code

if __name__=="__main__": sys.exit(main())

