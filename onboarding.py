"""Unprivileged background setup control for Decky. No package URLs or commands come from the UI."""
from pathlib import Path
import json, os, subprocess, time

def timing(info,now):
    info['elapsed']=max(0,int(now-info['started']))
    info['quiet']=max(0,int(now-info.get('updated',info['started'])))
    return info

def state(base):
    profile=base/'ge'
    if (profile/'pfx/drive_c/users/steamuser/AppData/Local/Wand').is_dir():
        return dict(phase='done',percent=100,message='Wand profile found.')
    try:
        info=json.loads((base/'install.json').read_text())
        if info.get('phase')=='running':
            pid=int(info['pid'])
            proc=Path('/proc')/str(pid)
            if pid<=0 or not proc.is_dir() or proc.stat().st_uid!=os.getuid() or not any(s.endswith(b'/installer.py') for s in (proc/'cmdline').read_bytes().split(b'\0')):
                return dict(phase='error',percent=0,message='Setup was interrupted. Retry to resume with verified downloads.')
            return timing(info,time.time())
        if info.get('phase')=='error':return info
    except (OSError,AttributeError,ValueError,TypeError,KeyError):
        pass
    return dict(phase='new',percent=0,message='Set up a dedicated Wand profile.')

def start(base,code):
    if os.geteuid()==0 or base.is_symlink() or base.stat().st_uid!=os.getuid():
        raise PermissionError('Use your own account.')
    current=state(base)
    if current['phase'] in ('running','done'):return current
    display=os.environ.get('DISPLAY') or ':0'
    unit=['/usr/bin/systemd-run','--user','--collect','--quiet','--unit=wand-bridge-install',
          '-p','WorkingDirectory='+str(base),'-p','UMask=0077',
          '-p','StandardOutput=append:'+str(base/'install.log'),
          '-p','StandardError=append:'+str(base/'install.log'),
          '--setenv=DISPLAY='+display]
    if os.environ.get('XAUTHORITY'):unit.append('--setenv=XAUTHORITY='+os.environ['XAUTHORITY'])
    unit.extend(['/usr/bin/python3',str(code/'installer.py')])
    try:
        env=os.environ.copy()
        runtime=env.setdefault('XDG_RUNTIME_DIR','/run/user/'+str(os.getuid()))
        env.setdefault('DBUS_SESSION_BUS_ADDRESS','unix:path='+runtime+'/bus')
        r=subprocess.run(unit,timeout=6,capture_output=True,env=env)
        if r.returncode and state(base)['phase']!='running':
            raise OSError('User service unavailable')
        for _ in range(12):
            time.sleep(.12)
            info=state(base)
            if info['phase'] in ('running','done'):return info
        return state(base)
    except (OSError,subprocess.TimeoutExpired):
        return dict(phase='error',percent=0,message='Cannot start setup. Restart Decky and retry.')

