"""User-local session management for Wand Bridge."""
import json, os, time, secrets, signal
from pathlib import Path
from library import BASE
STATE=BASE/'panel-session.json'

def rotate_legacy(prefix):
    # Wand picks the old profile if its capture helper has recreated this directory.
    root=prefix/'pfx/drive_c/users/steamuser/AppData/Roaming'
    old=root/'wemod'
    if old.is_dir() and not old.is_symlink() and (root/'Wand').is_dir() and all(
            p.name in ('games','weobs') for p in old.iterdir()):
        # Keep prior capture metadata. Never overwrite or remove either profile.
        archive=root/'.wand-bridge-capture'
        archive.mkdir(mode=0o700,exist_ok=True)
        old.rename(archive/(str(time.time_ns())+'-wemod'))

def publish(prefix,expected,window,signin=False):
    tmp=STATE.with_suffix('.tmp')
    data={'pid':os.getpid(),'born':Path('/proc/self/stat').read_text().split(') ')[-1].split()[19],
          'prefix':str(prefix),'app':expected,'session':secrets.token_hex(12),'created':time.time(),'window':window,'signin':signin}
    tmp.write_text(json.dumps(data))
    tmp.chmod(0o600)
    tmp.replace(STATE)
    return data["session"]

def belongs_to_client(name,cmd,env,prefix,display,marker):
    return (bool(marker) and name=='CrBrowserMain' and
            cmd.lower().replace(b'\\',b'/').endswith(b'/wand.exe') and
            b'WAND_BRIDGE_OWNER='+marker.encode() in env and
            b'DISPLAY='+display.encode() in env and
            any(a.rstrip(b'/')==b'WINEPREFIX='+bytes(prefix)+b'/pfx' for a in env))

def stop_client(prefix,display,marker):
    # Only our tagged Wand client. A process handle prevents PID reuse during checks.
    if not hasattr(os,'pidfd_open') or not hasattr(signal,'pidfd_send_signal'):return False
    stopped=False
    for p in Path('/proc').glob('[0-9]*'):
        try:
            if p.stat().st_uid!=os.getuid() or (p/'comm').read_text().strip()!='CrBrowserMain':continue
            fd=os.pidfd_open(int(p.name))
            try:
                env=(p/'environ').read_bytes().split(b'\0')
                cmd=(p/'cmdline').read_bytes().split(b'\0')[0]
                if belongs_to_client((p/'comm').read_text().strip(),cmd,env,prefix,display,marker):
                    signal.pidfd_send_signal(fd,signal.SIGTERM)
                    stopped=True
            finally:os.close(fd)
        except (ValueError,OSError):pass
    return stopped

def retire_stale(display):
    # Caller holds game.lock. Never retire a live launcher or a profile with a game.
    try:
        if STATE.is_symlink() or not STATE.is_file():return False
        data=json.loads(STATE.read_text())
        proc=Path('/proc')/str(int(data['pid']))
        if proc.exists() and (proc/'stat').read_text().split(') ')[-1].split()[19]==data['born']:return False
        prefix=Path(data['prefix']).resolve()
        if prefix.name!='ge' or not prefix.is_relative_to(BASE.resolve()):return False
        if game_pids(prefix):return False
        if stop_client(prefix,display,data['session']):time.sleep(1)
        STATE.unlink(missing_ok=True)
        return True
    except (OSError,ValueError,KeyError,IndexError,TypeError,AttributeError):return False



def game_pids(prefix):
    matches=[]
    for p in Path('/proc').glob('[0-9]*'):
        try:
            if p.stat().st_uid!=os.getuid():continue
            cmd=(p/'cmdline').read_bytes().split(bytes(1))[0].lower().replace(bytes([92]),b'/')
            if b'/steamapps/common/' not in cmd or b'.exe' not in cmd or cmd.endswith(b'/xalia.exe'):continue
            env=(p/'environ').read_bytes().split(bytes(1))
            if not any(a.rstrip(b'/')==b'WINEPREFIX='+bytes(prefix)+b'/pfx' for a in env):continue
            if b'DISPLAY='+os.environ.get('DISPLAY','').encode() not in env:continue
            matches.append(int(p.name))
        except (OSError,ValueError):pass
    return matches

def wait_game(game,prefix,display,marker):
    # Steam's Proton wrapper may wait on Wine even after the game window exits.
    seen=False
    missing=0
    while game.poll() is None:
        if game_pids(prefix):
            seen=True
            missing=0
        elif seen:
            missing+=1
            if missing>=5:
                stop_client(prefix,display,marker)
                break
        time.sleep(2)
    return game.wait()
