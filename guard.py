"""Coordinate game startup with the retired standalone sign-in service."""
from pathlib import Path
import os, subprocess, time

UNIT='wand-bridge-signin.service'

def locked(base):
    import fcntl
    with (base/'game.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return True
    return False

def holder(base):
    st=(base/'game.lock').stat()
    target=(os.major(st.st_dev),os.minor(st.st_dev),st.st_ino)
    for line in Path('/proc/locks').read_text().splitlines():
        fields=line.split()
        if len(fields)<6 or fields[1]!='FLOCK':continue
        major,minor,inode=fields[5].split(':')
        if (int(major,16),int(minor,16),int(inode))==target:
            return fields[4]
    return ''

def service(*args):
    env=os.environ.copy()
    runtime=env.setdefault('XDG_RUNTIME_DIR','/run/user/'+str(os.getuid()))
    env.setdefault('DBUS_SESSION_BUS_ADDRESS','unix:path='+runtime+'/bus')
    return subprocess.run(['/usr/bin/systemctl','--user',*args],env=env,timeout=4,
                          text=True,capture_output=True,check=True).stdout.strip()

def legacy(base,code):
    try:
        pid=holder(base)
        if not pid.isdecimal() or int(pid)<=1:return False
        p=Path('/proc')/pid
        if p.stat().st_uid!=os.getuid():return False
        args=(p/'cmdline').read_bytes().split(b'\0')
        if bytes(code/'signin.py') not in args[:5]:return False
        return service('show',UNIT,'-p','MainPID','--value')==pid
    except (OSError,ValueError,subprocess.SubprocessError):return False

def release(base,code):
    if not legacy(base,code):return False
    try:service('stop','--no-block',UNIT)
    except (OSError,subprocess.SubprocessError):return False
    for _ in range(20):
        if not locked(base):return True
        time.sleep(.2)
    return False

