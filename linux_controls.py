"""Opt-in local single-player provider. No code loading, network or game inspection."""
import json, os, re, secrets, stat, tempfile, time
from pathlib import Path

def folder(base, app):
    if type(app) is not int or not 0 < app < 2**32:raise ValueError()
    return base / ('native-' + str(app))

def check(path, directory=False):
    info=path.lstat()
    if not (stat.S_ISDIR if directory else stat.S_ISREG)(info.st_mode):raise ValueError()
    if hasattr(os,'getuid') and (info.st_uid!=os.getuid() or info.st_mode & 0o077):raise ValueError()
    if not directory and (info.st_size>16384 or info.st_nlink!=1 or not 0<=time.time()-info.st_mtime<=6):raise ValueError()

def load(path):
    check(path)
    with path.open('rb') as f:
        data=json.loads(f.read(16385))
    if not isinstance(data,dict):raise ValueError()
    return data

def publish(path,data):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        tmp=Path(f.name)
        f.write(json.dumps(data,allow_nan=False).encode())
    try:tmp.replace(path)
    finally:tmp.unlink(missing_ok=True)

def valid_controls(items):
    return (isinstance(items,dict) and 1<=len(items)<=32 and
        all(isinstance(k,str) and k.isprintable() and k.strip()==k and 1<=len(k)<=48
            and type(v) is bool for k,v in items.items()))

def invoke(base,req):
    """Only accept a request matching the latest provider and its exact state."""
    app=req.get('playing')
    stale=dict(phase='idle',message='Native controls unavailable. Reopen the game panel.')
    try:
        root=folder(base,app)
        check(root,True)
        data=load(root/'state.json')
        items=data.get('controls')
        sid=data.get('session')
        if (data.get('single_player') is not True or data.get('app')!=app or data.get('version')!=1
            or not isinstance(sid,str) or not re.fullmatch('[a-f0-9]{32}',sid)
            or not valid_controls(items)):raise ValueError()
        session='linux-'+sid
        state=dict(phase='linux',app=str(app),session=session,message='Single-player controls provided by the game or mod.',
                   items=[dict(id=i,name=k,checked=v) for i,(k,v) in enumerate(items.items())])
        if req.get('op')=='status':return state
        name=req.get('name')
        value=req.get('value')
        if (req.get('op')!='change' or req.get('session')!=session or req.get('confirm') is not True
            or type(value) is not bool or name not in items or items[name]==value):return stale
        try:
            pending=load(root/'request.json')
            if pending.get('session')==sid and pending.get('expires',0)>time.time():
                state['message']='Waiting for the previous change. Try again after the game updates.'
                return state
        except (OSError,ValueError,TypeError,RecursionError):pass
        publish(root/'request.json',dict(session=sid,name=name,value=value,expires=time.time()+5))
        state['message']='Request sent. Waiting for the game to report its state.'
        return state
    except (OSError,ValueError,TypeError,RecursionError):
        return stale if req.get('op')!='status' else None

class Provider:
    """Reference game-side adapter. Call tick from a cooperating game's update loop."""
    def __init__(self,app,base=None):
        self.app=app
        self.root=folder(base or Path.home()/'.local/share/wand-bridge',app)
        self.root.mkdir(mode=0o700,parents=True,exist_ok=True)
        check(self.root,True)
        self.sid=secrets.token_hex(16)

    def close(self):
        self.sid=None
        (self.root/'state.json').unlink(missing_ok=True)

    def tick(self,controls,*,single_player):
        if not self.sid:return None
        if single_player is not True or not valid_controls(controls):
            self.close()
            return None
        publish(self.root/'state.json',dict(version=1,app=self.app,session=self.sid,
                single_player=True,controls=controls))
        path=self.root/'request.json'
        try:
            claimed=self.root/('reading-'+self.sid+'.json')
            path.replace(claimed)
            try:data=load(claimed)
            finally:claimed.unlink(missing_ok=True)
            k,v=data.get('name'),data.get('value')
            if (data.get('session')==self.sid and k in controls and type(v) is bool and
                controls[k]!=v and 0<data['expires']-time.time()<=5):
                return k,v
        except (OSError,ValueError,TypeError,KeyError,RecursionError):pass
