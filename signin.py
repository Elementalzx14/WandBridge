"""Standalone official Wand sign-in. No game, browser bridge or credential handling."""
from pathlib import Path
import os, re, subprocess, sys, tempfile, time

MESSAGES={
 'start':'Starting Wand in Desktop Mode…',
 'running':'The launcher is running. Exit Wand fully when finished.',
 'closed':'Wand exited. If you saw your library, you can select Decky controls.',
 'failed':'Wand exited with an error. Check GE-Proton and the Wand installation.',
 'busy':'Close your game or existing Wand session first.',
 'missing':'Wand or GE-Proton is missing. Check setup.',
 'display':'Open Wand Bridge Sign-In from the Desktop Mode application menu.'
}

def mark(base,phase):
    with tempfile.NamedTemporaryFile(dir=base,delete=False) as f:
        f.write(phase.encode())
    Path(f.name).replace(base/'desktop-signin-state')
    if phase in ('busy','failed','missing','start'):
        try:
            subprocess.run(['/usr/bin/notify-send','Wand Bridge',MESSAGES[phase]],
                           capture_output=True,timeout=3)
        except (OSError,subprocess.TimeoutExpired):pass

def status(base):
    f=base/'desktop-signin-state'
    try:
        if f.is_symlink() or not f.is_file() or f.stat().st_size>20:return ''
        phase=f.read_text()
        if time.time()-f.stat().st_mtime>86400:return ''
        if phase in ('running','start') and not busy(base):return 'Last sign-in launcher session ended.'
        return MESSAGES.get(phase,'')
    except (OSError,UnicodeError):return ''

def busy(base):
    import fcntl
    try:
        with (base/'game.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    return False

def entry(code):
    script=(code/'signin.py').as_posix()
    if not code.is_absolute() or not re.fullmatch(r'[A-Za-z0-9_./ +():-]+',script):
        raise ValueError('Unsupported plugin path')
    return ('[Desktop Entry]\nType=Application\nName=Wand Bridge Sign-In\n'
            'Comment=Sign in privately using the Wand desktop app\n'
            f'Exec=/usr/bin/python3 -I "{script}" --desktop\n'
            'Terminal=false\nIcon=applications-games\nCategories=Game;\n').encode()

def menu(home,code,enabled=None):
    if enabled is not None and type(enabled) is not bool:raise ValueError()
    parent=home/'.local/share/applications'
    target=parent/'wand-bridge-signin.desktop'
    if enabled is True:parent.mkdir(parents=True,exist_ok=True)
    if not parent.exists():return False
    if parent.is_symlink() or not parent.resolve().is_relative_to(home.resolve()) or parent.stat().st_uid!=os.getuid():
        raise PermissionError('Unexpected desktop directory')
    data=entry(code)
    if target.is_symlink():raise PermissionError('Existing link')
    if target.exists():
        if not target.is_file() or target.stat().st_size!=len(data) or target.read_bytes()!=data:
            raise FileExistsError('Existing entry is different')
        if enabled is False:target.unlink()
        return enabled is not False
    if enabled is True:
        with target.open('xb') as f:f.write(data)
        return True
    return False

def overview(home,base,code):
    try:return dict(installed=menu(home,code),message=status(base))
    except (OSError,ValueError):return dict(installed=False,message='Cannot manage the sign-in menu entry. Check for a conflicting file.')

def main():
    import fcntl
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    from library import BASE, STEAM, wand_app
    from runtime import rotate_legacy
    if os.geteuid()==0 or BASE.is_symlink() or BASE.stat().st_uid!=os.getuid():return 1
    os.umask(0o077)
    if sys.argv[1:]!=['--desktop'] or not os.environ.get('DISPLAY') or os.environ.get('XDG_CURRENT_DESKTOP','').lower()=='gamescope':
        mark(BASE,'display')
        return 4
    data=BASE/'ge'
    app=wand_app(data)
    tool=STEAM/'compatibilitytools.d/GE-Proton10-25/proton'
    watcher=Path(__file__).resolve().with_name('keep-outbox.py')
    if not app or not tool.is_file() or data.is_symlink():
        mark(BASE,'missing')
        return 2
    with (BASE/'game.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            mark(BASE,'busy')
            return 3
        mark(BASE,'start')
        rotate_legacy(data)
        env=dict(os.environ,STEAM_COMPAT_CLIENT_INSTALL_PATH=str(STEAM),
                 STEAM_COMPAT_DATA_PATH=str(data),PROTON_USE_XALIA='0',WINEDEBUG='-all',
                 WINEDLLOVERRIDES='version=n,b;mscoree=n,b')
        for k in ('LD_PRELOAD','WINEPREFIX','STEAM_COMPAT_TOOL_PATHS'):env.pop(k,None)
        client=subprocess.Popen([sys.executable,str(watcher),str(tool),'run',str(app),'--disable-gpu'],env=env,cwd=app.parent,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)

        try:rc=client.wait(timeout=3)
        except subprocess.TimeoutExpired:
            mark(BASE,'running')
            rc=client.wait()
        mark(BASE,'failed' if rc else 'closed')
        return rc

if __name__=='__main__':
    try:sys.exit(main())
    except OSError:
        from library import BASE
        if os.geteuid()!=0 and not BASE.is_symlink() and BASE.stat().st_uid==os.getuid():
            mark(BASE,'failed')
        sys.exit(1)
