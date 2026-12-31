"""User-scoped installer. All downloads have fixed versions and pinned SHA-256 digests."""
import contextlib, hashlib, json, os, re, shutil, signal, subprocess, sys, tempfile, time, zipfile
from pathlib import Path
from compatibility import import_library, find_component
from library import BASE, STEAM, wand_app

GE='GE-Proton10-25'
TOOL=STEAM/'compatibilitytools.d'/GE
CACHE=BASE/'downloads'
STATUS=BASE/'install.json'
TARGET=BASE/'ge'
FILES={
 'GE-Proton10-25.tar.gz':('https://github.com/GloriousEggroll/proton-ge-custom/releases/download/GE-Proton10-25/GE-Proton10-25.tar.gz','b0e4a71cd8a6110a222934d5512725110c0e3b780f5f293d127a6d1eb9c8ba6d'),
 'dotnet40/dotNetFx40_Full_x86_x64.exe':('https://download.microsoft.com/download/9/5/A/95A9616B-7A37-4AF6-BC36-D6EA96C8DAAE/dotNetFx40_Full_x86_x64.exe','65e064258f2e418816b304f646ff9e87af101e4c9552ab064bb74d281c38659f'),
 'dotnet48/ndp48-x86-x64-allos-enu.exe':('https://download.visualstudio.microsoft.com/download/pr/7afca223-55d2-470a-8edc-6a1739ae3252/abd170b4b0ec15ad0222a809b761a036/ndp48-x86-x64-allos-enu.exe','95889d6de3f2070c07790ad6cf2000d33d9a1bdfc6a381725ab82ab1c314fd53'),
 'dwrite.nupkg':('https://api.nuget.org/v3-flatcontainer/microsoft.windowsappsdk.dwrite/2.1.0/microsoft.windowsappsdk.dwrite.2.1.0.nupkg','91746abd6a780b84001f9c465507830d5a24c79912bc4aa0d35938c71c1c6b5f'),
 'Wand-12.82.0.exe':('https://storage-cdn.wemod.com/app/releases/stable/Wand-12.82.0.exe','c8f3aa226c0fecdb3a47a496462895dd833d9113570a2ecb56acbba3ac7ac827')}
class SetupError(Exception): pass

def status(message,percent=0,phase='running',*,detail='',quiet=False):
    record=dict(message=message,percent=percent,phase=phase,pid=os.getpid(),started=START,updated=time.time(),detail=detail)
    tmp=STATUS.with_suffix('.tmp')
    tmp.write_text(json.dumps(record))
    tmp.replace(STATUS)
    if not quiet:print(percent,phase,message,flush=True)

def sha(path):
    digest=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1048576),b''):digest.update(chunk)
    return digest.hexdigest()

def run(args,env=None,timeout=900,monitor=None):
    proc=subprocess.Popen(args,env=env,stdin=subprocess.DEVNULL,start_new_session=True)
    try:
        deadline=time.monotonic()+timeout
        while True:
            remaining=deadline-time.monotonic()
            if remaining<=0:raise subprocess.TimeoutExpired(args,timeout)
            try:
                rc=proc.wait(timeout=min(2,remaining) if monitor else remaining)
                break
            except subprocess.TimeoutExpired:
                if not monitor or time.monotonic()>=deadline:raise
                monitor()
        if monitor:monitor()
    except BaseException:
        try:os.killpg(proc.pid,signal.SIGTERM)
        except ProcessLookupError:pass
        try:proc.wait(6)
        except subprocess.TimeoutExpired:
            try:os.killpg(proc.pid,signal.SIGKILL)
            except ProcessLookupError:pass
            proc.wait()
        raise
    if rc:raise SetupError(f'{Path(args[0]).name} exited with code {rc}. Check install.log and retry.')

def download(key):
    url,digest=FILES[key]
    dest=CACHE/key
    dest.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    if dest.is_file() and sha(dest)==digest:return dest
    partial=dest.with_suffix(dest.suffix+'.part')
    run(['/usr/bin/curl','-q','--proto','=https','--proto-redir','=https','-fsSL','--retry','2','--connect-timeout','20','--max-time','900','--max-filesize','1800000000','-o',partial,url],timeout=2800)
    if sha(partial)!=digest:
        partial.unlink()
        raise SetupError(f'{dest.name} failed verification. Nothing from this download was run.')
    partial.replace(dest)
    return dest

PACKAGES={
 'dotnet48/ndp48-x86-x64-allos-enu.exe':'.NET 4.8',
 'dotnet40/dotNetFx40_Full_x86_x64.exe':'.NET 4',
 'Wand-12.82.0.exe':'Wand',
 'dwrite.nupkg':'DWriteCore'
}

def packages():
    # Only the main thread publishes the shared status file.
    from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
    queue=iter(PACKAGES)
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending={}
        def submit():
            key=next(queue,None)
            if key:pending[pool.submit(download,key)]=key
        submit()
        submit()
        verified=0
        previous=None
        while pending:
            names=[]
            size=0
            for key in pending.values():
                names.append(PACKAGES[key])
                try:size+=(CACHE/(key+'.part')).stat().st_size
                except OSError:pass
            detail=f'{verified} of {len(PACKAGES)} verified'
            if size:detail+=f' · Active files {size/1048576:.1f} MiB'
            progress=(', '.join(names),detail)
            if previous!=progress:
                status('Getting and verifying '+progress[0],20+verified*4,detail=detail)
                previous=progress
            done,_=wait(pending,timeout=2,return_when=FIRST_COMPLETED)
            for future in done:
                pending.pop(future)
                future.result()
                verified+=1
            for _ in done:submit()
    status('All four packages verified',36)

def net_event(line):
    # Winetricks may print file names, paths and environment details. Only emit fixed labels.
    text=line.lower().strip()
    if not text.startswith((b'executing ',b'running ')):return None
    if b'ndp48-x86-x64-allos-enu.exe' in text:return (66,'Running the .NET 4.8 installer')
    if b'dotnetfx40_full_x86_x64.exe' in text:return (56,'Running the .NET 4 installer')
    if b'load_dotnet40' in text:return (54,'Preparing .NET 4')
    if b'load_win10' in text:return (72,'Configuring the Windows profile')
    return None

def net_monitor():
    log=BASE/'install.log'
    try:offset=log.stat().st_size
    except OSError:offset=0
    stage=52
    label='Preparing .NET Framework'
    tail=b''
    def poll():
        nonlocal offset,stage,label,tail
        try:
            with log.open('rb') as stream:
                stream.seek(offset)
                chunk=stream.read(262144)
                offset=stream.tell()
        except OSError:return
        if not chunk:return
        lines=(tail+chunk).split(b'\n')
        tail=lines.pop()[-4096:]
        for line in lines:
            event=net_event(line)
            if event and event[0]>stage:stage,label=event
        status(label,stage,quiet=True)
    return poll



def tool_install():
    if not TOOL.exists():
        status('Downloading GE-Proton 10-25',5)
        arc=download(GE+'.tar.gz')
        TOOL.parent.mkdir(exist_ok=True)
        status('Installing GE-Proton for this user',15)
        with tempfile.TemporaryDirectory(dir=TOOL.parent) as tmp:
            run(['/usr/bin/bsdtar','-xf',arc,'-C',tmp],timeout=420)
            if not (Path(tmp)/GE/'proton').is_file():raise SetupError('Incomplete GE-Proton package.')
            (Path(tmp)/GE).rename(TOOL)
    for tool in ('proton','protonfixes/winetricks','files/bin/wine','files/bin/wineserver'):
        if not os.access(TOOL/tool,os.X_OK):raise SetupError('GE-Proton 10-25 is incomplete. Repair it in ProtonUp-Qt.')
    if sha(TOOL/'protonfixes/winetricks')!='253a809016842db5da620404581bc61eab8c90a4c430e6cf7ca5b5f9a153c6ec':
        raise SetupError('GE-Proton Winetricks differs from the tested build. Reinstall GE-Proton 10-25.')

@contextlib.contextmanager
def workspace():
    with tempfile.TemporaryDirectory(prefix='install-',dir=BASE,ignore_cleanup_errors=True) as root:
        try:yield root
        finally:
            prefix=Path(root)/'ge/pfx'
            if (prefix/'system.reg').is_file():
                env=dict(os.environ,WINEPREFIX=str(prefix))
                for flag in ('-k','-w'):
                    try:subprocess.run([TOOL/'files/bin/wineserver',flag],env=env,timeout=15)
                    except (OSError,subprocess.TimeoutExpired):pass

def install():
    if TARGET.exists() or TARGET.is_symlink():
        if wand_app(TARGET):
            status('Existing Wand profile preserved.',100,'done')
            return
        raise SetupError('An incomplete profile already exists. Nothing was overwritten.')
    if not (STEAM/'steamapps').is_dir():raise SetupError('Open Steam first.')
    if shutil.disk_usage(BASE).free<9*1024**3:raise SetupError('Free 9 GB on internal storage and retry.')
    for binary in ('curl','bsdtar','unzip'):
        if not shutil.which(binary):raise SetupError('Missing SteamOS utility '+binary+'.')
    status("Checking your Windows component before downloading",2)
    state,component_data=find_component(Path.home(),BASE)
    if component_data is None:
        errors={
            'missing':'Place an authorized x64 Windows ISO or version.dll in Downloads/WandBridge, then retry.',
            'unrecognized':'Unsupported version.dll. Only the tested build 10.0.26100.1150 is accepted. See README.',
            'reader':'7-Zip unavailable. Supply the verified version.dll instead.',
            'space':'Free the size of the ISO plus 2 GB. Maximum ISO size is 10 GiB.',
            'multiple':'Keep one ISO in Downloads/WandBridge or name your choice Windows.iso.',
            'media':'Cannot read the image. Try an intact x64 install.wim or the tested version.dll.'
        }
        raise SetupError(errors.get(state,'Unable to verify version.dll. See README.'))
    tool_install()
    packages()
    with workspace() as root:
        ge=Path(root)/'ge'
        ge.mkdir()
        pfx=ge/'pfx'
        env=dict(os.environ,STEAM_COMPAT_CLIENT_INSTALL_PATH=str(STEAM),STEAM_COMPAT_DATA_PATH=str(ge),
                 PROTON_USE_XALIA='0',WINEDEBUG='-all',DISPLAY=os.environ.get('DISPLAY') or ':0')
        for k in ('LD_PRELOAD','WINEPREFIX','STEAM_COMPAT_TOOL_PATHS','WINEDLLOVERRIDES'):env.pop(k,None)
        status('Creating an isolated Proton profile',40)
        run([TOOL/'proton','run','cmd.exe','/c','exit','0'],env,240)
        if not (pfx/'system.reg').is_file():raise SetupError('Proton did not initialize the profile.')
        we=dict(env,WINEPREFIX=str(pfx),PATH=str(TOOL/'files/bin')+':/usr/bin:/bin',
                WINE='wine',WINESERVER='wineserver',W_CACHE=str(CACHE),WINETRICKS_DOWNLOADER='curl',
                WINETRICKS_LATEST_VERSION_CHECK='disabled',WINETRICKS_OPT_UNATTENDED='1')
        status('Finishing the new Proton profile',44)
        run([TOOL/'files/bin/wineserver','-w'],we,90)
        status('Checking Windows application folders',48)
        run([TOOL/'files/bin/wine','cmd.exe','/c','echo','%AppData%'],we,90)
        status('Preparing .NET Framework',52)
        try:
            run([TOOL/'protonfixes/winetricks','-q','dotnet48','win10'],we,1400,monitor=net_monitor())
        except subprocess.TimeoutExpired:
            raise SetupError('.NET setup timed out. Retry to reuse verified downloads.')
        status('Waiting for Windows setup to finish',74)
        run([TOOL/'files/bin/wineserver','-w'],we,90)
        status('Verifying .NET 4.8',76)
        if not re.search(rb'"Release"=dword:0008[0-9a-f]{4}',(pfx/'system.reg').read_bytes(),re.I):
            raise SetupError('No .NET 4.8 release marker after setup.')
        drive=pfx/'drive_c'
        status('Installing DWriteCore',78)
        with zipfile.ZipFile(CACHE/'dwrite.nupkg') as z:
            (drive/'windows/system32/DWriteCore.dll').write_bytes(z.read('runtimes-framework/win-x64/native/DWriteCore.dll'))
        status('Installing Wand for this profile',84)
        env['WINEDLLOVERRIDES']='mscoree=n,b'
        run([TOOL/'proton','run',CACHE/'Wand-12.82.0.exe','--silent'],env,300)
        run([TOOL/'files/bin/wineserver','-w'],we,90)
        status('Checking Wand installation',92)
        if not wand_app(ge):raise SetupError('Wand did install completely.')
        status('Linking the Steam library',96)
        link=drive/'Program Files (x86)/Steam/steamapps'
        link.parent.mkdir(exist_ok=True,parents=True)
        if not link.exists() and not link.is_symlink():link.symlink_to(STEAM/'steamapps',target_is_directory=True)
        if link.resolve()!=(STEAM/'steamapps').resolve():raise SetupError('Conflicting Steam library path in the new profile.')
        if TARGET.exists() or TARGET.is_symlink():raise SetupError('Another installation appeared. Kept existing profile.')
        status("Installing the verified component",98)
        component=import_library(ge,Path.home(),component_data)
        if component!='installed':raise SetupError("Unexpected Wine library. Existing files were preserved.")
        (BASE/'window-mode').touch(mode=0o600)
        ge.rename(TARGET)
    status('Installed. Launch an enabled game to sign in.',100,'done')

START=time.time()
def main():
    import fcntl
    if os.geteuid()==0 or not sys.platform.startswith('linux'):return 2
    os.umask(0o077)
    BASE.mkdir(parents=True,mode=0o700,exist_ok=True)
    if BASE.is_symlink() or BASE.stat().st_uid!=os.getuid():return 2
    with (BASE/'install.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return 3
        try:
            status('Checking SteamOS and free space',1)
            install()
            return 0
        except Exception as e:
            import traceback
            traceback.print_exc()
            status(str(e) if isinstance(e,SetupError) else 'Setup stopped. Check install.log and retry.',0,'error')
            return 1
if __name__=='__main__':sys.exit(main())

