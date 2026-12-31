import asyncio, os, importlib.util, json
from pathlib import Path
import subprocess, tempfile
CODE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("wand_library",Path(__file__).with_name("library.py"))
lib=importlib.util.module_from_spec(spec)
spec.loader.exec_module(lib)
BASE,STEAM,WIN,games=lib.BASE,lib.STEAM,lib.WIN,lib.games

on_spec=importlib.util.spec_from_file_location("wand_onboarding",CODE/"onboarding.py")
setup=importlib.util.module_from_spec(on_spec)
on_spec.loader.exec_module(setup)

comp_spec=importlib.util.spec_from_file_location("wand_component",CODE/"compatibility.py")
component=importlib.util.module_from_spec(comp_spec)
comp_spec.loader.exec_module(component)

login_spec=importlib.util.spec_from_file_location("wand_signin",CODE/"signin.py")
login=importlib.util.module_from_spec(login_spec)
login_spec.loader.exec_module(login)

guard_spec=importlib.util.spec_from_file_location("wand_guard",CODE/"guard.py")
guard=importlib.util.module_from_spec(guard_spec)
guard_spec.loader.exec_module(guard)

saved_spec=importlib.util.spec_from_file_location('wand_saved',CODE/'saved.py')
saved=importlib.util.module_from_spec(saved_spec)
saved_spec.loader.exec_module(saved)

linux_spec=importlib.util.spec_from_file_location('wand_linux',CODE/'linux_controls.py')
linux=importlib.util.module_from_spec(linux_spec)
linux_spec.loader.exec_module(linux)

class Plugin:
    async def saved_options(self,account):
        if self._error or os.geteuid()==0:return None
        return await asyncio.to_thread(saved.read,STEAM,account,BASE,CODE,Path.home())

    async def close_old_signin(self):
        if self._error or os.geteuid()==0:return False
        async with self._panel_lock:
            return await asyncio.to_thread(guard.release,BASE,CODE)

    async def prepare_signin(self):
        if self._error or os.geteuid()==0:raise RuntimeError('Setup unavailable')
        async with self._panel_lock:
            (BASE/'signin-next').touch(mode=0o600)
            (BASE/'window-mode').unlink(missing_ok=True)
            return True

    async def desktop_menu(self,enabled):
        if enabled is not False:raise ValueError()
        if self._error or os.geteuid()==0 or type(enabled) is not bool:raise ValueError()
        async with self._panel_lock:
            return await asyncio.to_thread(login.menu,Path.home(),CODE,enabled)

    async def show_client(self,enabled):
        if self._error or os.geteuid()==0 or type(enabled) is not bool:raise ValueError()
        flag=BASE/'show-client'
        if enabled:flag.touch(mode=0o600)
        else:flag.unlink(missing_ok=True)
        return flag.exists()

    async def check_component(self):
        if self._error or os.geteuid()==0:raise RuntimeError("Setup unavailable")
        async with self._panel_lock:
            return await asyncio.to_thread(component.retry,BASE)

    async def install_state(self):
        if self._error:return dict(phase="error",percent=0,message=self._error)
        return await asyncio.to_thread(setup.state,BASE)

    async def install_wand(self):
        if self._error or os.geteuid()==0:raise RuntimeError("Setup unavailable")
        async with self._panel_lock:
            return await asyncio.to_thread(setup.start,BASE,CODE)

    def _prepare(self):
        if os.geteuid()==0:raise RuntimeError("Run as the Steam user")
        BASE.mkdir(mode=0o700,parents=True,exist_ok=True)
        if BASE.is_symlink() or BASE.stat().st_uid!=os.getuid():raise OSError("Invalid user data path")
        for name,data in [('launch.py',(CODE/'launch.py').read_bytes()),('plugin-path',str(CODE).encode())]:
            with tempfile.NamedTemporaryFile(dir=BASE,delete=False) as tmp:
                tmp.write(data)
            Path(tmp.name).replace(BASE/name)

    async def _main(self):
        self._panel_lock=asyncio.Lock()
        self._error=""
        try:await asyncio.to_thread(self._prepare)
        except OSError:self._error="Cannot write the Wand Bridge data folder."

    async def _unload(self):
        pass

    async def scan(self):
        if os.geteuid()==0:
            raise RuntimeError("Run as the Deck user")
        return await asyncio.to_thread(self._scan)

    def _scan(self):
        link=WIN/"steamapps"
        found=sorted([dict(id=int(i),name=d.get("name",p.name),
                 cmd=lib.command(i,BASE/"launch.py"),legacy=[
                     lib.command(i,Path.home()/"WandDeck-Test/steam-bridge.py"),
                     '/usr/bin/python3 "'+str(CODE/'steam-bridge.py')+'" '+i+' %command%'])
                 for i,d,p in games()],key=lambda x:x["name"].casefold())
        try:linked=link.is_symlink() and link.resolve()==(STEAM/"steamapps").resolve()
        except (OSError,RuntimeError):linked=False
        issue=self._error
        window=(BASE/"window-mode").exists()
        app=lib.wand_app(BASE/"ge")
        verified=component.available(BASE/"ge")
        if not issue:
            if not (STEAM/"steamapps").is_dir():issue="Steam library unavailable. Native SteamOS Steam required."
            elif not app:issue="Install Wand below or import your existing profile."
            elif not linked:issue="The Wand profile needs a Steam library link. See README."
            elif not verified:issue="Wand installed. Trainers need a verified Windows version.dll."
            elif not window and not os.access("/usr/bin/xdotool",os.X_OK):issue="xdotool unavailable. Enable Private window only."
            elif not window:
                try:
                    ok=subprocess.run(["/usr/bin/python3","-I","-c","import aiohttp"],timeout=4,capture_output=True).returncode==0
                except (OSError,subprocess.TimeoutExpired):ok=False
                if not ok:issue="Python aiohttp unavailable. Enable Private window only."
        log=BASE/"bridge-status.txt"
        try:
            status=log.read_text(errors="replace")[:250]
            stamp=log.stat().st_mtime
            if lib.previous_native(status,stamp,STEAM,BASE):
                status=status.replace('Unrecognized launch command.', 'Native Linux executable detected.')
            elif stamp<(BASE/'plugin-path').stat().st_mtime:status=''
        except OSError:status=""
        desktop=login.overview(Path.home(),BASE,CODE) if not issue or app else dict(installed=False,message='')
        old=guard.legacy(BASE,CODE) if app and not self._error else False
        skipped='Launching normally.' in status
        native_id=None
        if skipped:
            for game in found:
                if status[5:]=='  '+str(game['id'])+' - Native Linux executable detected. Launching normally.':
                    native_id=game['id']
                    status=game['name']+' launched natively. No Linux controls reported. Windows trainers cannot control this build.'
                    break
        if old:issue='An old standalone Wand sign-in service is still running.'
        return dict(native=native_id,old=old,skipped=skipped,signin=(BASE/"signin-next").exists() and not window,desktop=desktop,visible=(BASE/"show-client").exists(),component=verified,window=window,games=found,linked=linked,ready=not issue,
                    status=issue or status or "Enable a single-player game under Manage games.")
    
    async def set_window(self, enabled):
        if type(enabled) is not bool or os.geteuid()==0 or self._error: return False
        path=BASE/'window-mode'
        if enabled:
            path.touch(mode=0o600)
            (BASE/'signin-next').unlink(missing_ok=True)
        else:path.unlink(missing_ok=True)
        return path.exists()

    async def controls(self, request):
        if os.geteuid()==0 or not isinstance(request,dict):raise ValueError('Invalid request')
        if request.get('op') not in {'status','select','start','stop','change','resume','continue'}:raise ValueError('Unknown command')
        payload=json.dumps(request,allow_nan=False).encode()
        if len(payload)>2400:raise ValueError('Request too large')
        if self._error:return dict(phase='idle',message='Plugin unavailable.')
        if request.get('op')=='status' or str(request.get('session','')).startswith('linux-'):
            async with self._panel_lock:
                result=await asyncio.to_thread(linux.invoke,BASE,request)
                if result is not None:return result
        if not (BASE/'panel-session.json').is_file():return dict(phase='idle',message='')
        async with self._panel_lock:
            proc=await asyncio.create_subprocess_exec('/usr/bin/python3','-I',str(CODE/'panel.py'),
                stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL,
                env={'PATH':'/usr/bin:/bin','HOME':str(Path.home()),'LANG':'C.UTF-8'})
            try:
                out,_=await asyncio.wait_for(proc.communicate(payload),6)
                return json.loads(out)
            except (ValueError,asyncio.TimeoutError):
                return dict(phase='waiting',message='Could not read Wand. Refresh to try again.')
            finally:
                if proc.returncode is None:
                    try:proc.kill()
                    except ProcessLookupError:pass
                    await proc.wait()
