"""Read visible Wand controls through its local Electron UI. No remote requests or account APIs."""
import asyncio, json, os, re, sys, time
from pathlib import Path
BASE=Path.home()/".local/share/wand-bridge"
CODE=Path(__file__).resolve().parent
STATE=BASE/'panel-session.json'

def session():
    try:
        s=json.loads(STATE.read_text())
        proc=Path('/proc')/str(int(s['pid']))
        if proc.stat().st_uid!=os.getuid() or proc.joinpath('stat').read_text().split(') ')[-1].split()[19]!=s['born']:return None
        p=Path(s['prefix']).resolve()
        if not p.is_relative_to(BASE.resolve()) or not str(s['app']).isdigit():return None
        return s
    except (OSError,ValueError,KeyError,IndexError,TypeError):return None

async def invoke(req):
    s=session()
    if not s:return {'phase':'idle','message':''}
    playing=req.get('playing')
    if playing and str(playing)!=str(s['app']):
        return dict(phase='other',message='Steam is running another title. Wand controls paused.')
    meta={'app':s['app'],'session':s['session']}
    if req.get('op')!='status' and req.get('session')!=s['session']:
        return dict(meta,phase='waiting',message='Session changed. Refresh.')
    # No client connection or page inspection until the player explicitly continues.
    flag=BASE/'signin-next'
    if s.get('signin') and flag.is_file():
        if req.get('op')!='continue':
            return dict(meta,phase='signin',message='Sign in with Wand')
        (BASE/'show-client').unlink(missing_ok=True)
        flag.unlink(missing_ok=True)
        return dict(meta,phase='waiting',message='Connecting to Wand…')
    if req.get('op')=='continue':
        return dict(meta,phase='waiting',message='Checking current session…')
    if s.get('window'):
        closed=BASE/'private-exited'
        try:exited=closed.read_text()==s['session']
        except OSError:exited=False
        if not exited:return dict(meta,phase='window',message='Private Wand window')
        if not os.access('/usr/bin/xdotool',os.X_OK):
            return dict(meta,phase='window',message='Window helper unavailable. Game remains open.')
        try:import aiohttp
        except ImportError:return dict(meta,phase='window',message='Missing aiohttp. Game remains open.')
        if req.get('op')=='resume':
            import tempfile
            with tempfile.NamedTemporaryFile(dir=BASE,delete=False) as f:f.write(s['session'].encode())
            Path(f.name).replace(BASE/'resume-controls')
            return dict(meta,phase='window',message='Reopening Wand with Decky controls…')
        return dict(meta,phase='window',message='Wand closed. Game still running.',canResume=True)
    if req.get('op')=='resume':return dict(meta,phase='waiting',message='Checking Decky controls…')
    try:
        import aiohttp
    except ImportError:
        return dict(meta,phase='blocked',message='Python aiohttp missing. Use window mode.')
    try:
        portfile=Path(s['prefix'])/'pfx/drive_c/users/steamuser/AppData/Roaming/Wand/DevToolsActivePort'
        if portfile.stat().st_mtime+1<s['created']: raise ValueError()
        port=int(portfile.read_text().splitlines()[0])
        if not 1024<=port<=65535:raise ValueError()
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=3),trust_env=False) as http:
            async with http.get(f'http://127.0.0.1:{port}/json/list',allow_redirects=False) as r:
                targets=await r.json()
            page=next((p for p in targets if p['type']=='page' and re.fullmatch(r'file:///C:/users/steamuser/AppData/Local/Wand/app-[0-9.]+/resources/app\.asar/index\.html([?#].*)?',p.get('url',''),re.I)),None)
            if not page or not re.fullmatch('[a-fA-F0-9]+',page['id']):raise ValueError()
            async with http.ws_connect(f"ws://127.0.0.1:{port}/devtools/page/{page['id']}") as ws:
                code=(CODE/'controls.js').read_text(encoding='utf-8-sig')
                args={k:req[k] for k in ('op','game','id','name','kind','value','confirm') if k in req}
                if args.get('op') not in ('status','select','start','stop','change'):raise ValueError()
                args['app']=s['app']
                args['elapsed']=max(0,time.time()-s['created'])
                expr='('+code+')('+json.dumps(args,allow_nan=False)+')'
                await ws.send_json(dict(id=1,method='Runtime.evaluate',params=dict(expression=expr,awaitPromise=True,returnByValue=True)))
                while True:
                    msg=await asyncio.wait_for(ws.receive_json(),3)
                    if msg.get('id')!=1:continue
                    if 'error' in msg or 'exceptionDetails' in msg.get('result',{}):
                        return dict(meta,phase='blocked',message='Wand could not process the request. Open Show Wand window.')
                    out=msg['result']['result']['value']
                    if not isinstance(out,dict):raise ValueError()
                    return dict(out,**meta)
    except (OSError,ValueError,IndexError,KeyError,TypeError,asyncio.TimeoutError,aiohttp.ClientError):
        if time.time()-s['created']>75:
            return dict(meta,phase='blocked',message='Wand is not responding. Check sign-in with Show Wand window.')
        return dict(meta,phase='waiting',message='Connecting to Wand...')

if __name__=='__main__':
    print(json.dumps(asyncio.run(invoke(json.load(sys.stdin)))))

