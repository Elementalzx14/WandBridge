"""Import a tested Windows compatibility library only from the user's own local files."""
import hashlib, os, tempfile, shutil, subprocess
from pathlib import Path

WINE='7a195cbe5f77a0391846890619e365a15d51383b9bd470c5c6957cdbb8dc2541'
WINDOWS={'cea99f212af557a9613150c5509631403ed0f05f5d9a06ac42039bd59b40e39a'}
LIB=Path('pfx/drive_c/windows/system32/version.dll')

def digest(b):return hashlib.sha256(b).hexdigest()

def extract(src,kind,names,out,limit):
    # Only stream the selected member to our own file. Never honor archive paths.
    import resource, sys
    guard="import resource,os,sys; n=int(sys.argv[1]); resource.setrlimit(resource.RLIMIT_FSIZE,(n,n)); os.execv(sys.argv[2],sys.argv[2:])"
    args=[sys.executable,'-I','-c',guard,str(limit),'/usr/bin/7z','e','-so','-bd','-y',
          '-ssc-', '-t'+kind, str(src), *names]
    out.seek(0)
    out.truncate()
    result=subprocess.run(args,stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.DEVNULL,timeout=300)
    out.seek(0)
    return result.returncode==0 and os.fstat(out.fileno()).st_size>0

def media_file(folder,profile):
    media=next((folder/n for n in ('install.wim','install.esd','Windows.iso')
                if (folder/n).is_file() and not (folder/n).is_symlink()),None)
    if media is None and folder.is_dir():
        images=[f for f in folder.iterdir() if f.suffix.lower()=='.iso' and not f.is_symlink() and f.is_file()]
        if len(images)>1:return 'multiple',None
        if images:media=images[0]
    if media is None:return 'missing',None
    if not Path('/usr/bin/7z').is_file():return 'reader',None
    member='Windows/System32/version.dll'
    with tempfile.TemporaryDirectory(dir=profile) as td:
        if media.suffix.lower()=='.iso':
            maximum=min(10*1024**3,shutil.disk_usage(td).free-2*1024**3)
            if maximum<media.stat().st_size:return 'space',None
            archive=Path(td)/'image.wim'
            with archive.open('w+b') as out:
                if not any(extract(media,kind,['sources/install.wim','sources/install.esd'],out,maximum)
                           for kind in ('udf','iso')):return 'media',None
            media=archive
        with tempfile.TemporaryFile(dir=td) as out:
            if not extract(media,'wim',[member,'1/'+member],out,1048576):return 'media',None
            data=out.read(1048576)
            if digest(data) not in WINDOWS:return 'unrecognized',None
            return 'installed',data

def find_component(home,profile):
    result='missing'
    for src in (home/'Downloads/WandBridge/version.dll',home/'WandDeck-Test/ge'/LIB):
        try:
            if not src.is_file() or src.is_symlink() or src.stat().st_size>1048576:continue
            data=src.read_bytes()
        except OSError:continue
        if digest(data) not in WINDOWS:
            if 'Downloads' in src.parts:result='unrecognized'
            continue
        return "installed",data
    else:
        try:
            state,data=media_file(home/'Downloads/WandBridge',profile)
        except (OSError,subprocess.TimeoutExpired):return "media",None
        return (result if state=='missing' else state),data

def import_library(profile,home,data=None):
    path=profile/LIB
    if profile.is_symlink() or not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(profile.resolve()):
        return 'unknown'
    if path.stat().st_size>1048576:return 'unknown'
    old=path.read_bytes()
    if digest(old) in WINDOWS:return 'installed'
    if digest(old)!=WINE:return 'unknown'
    if data is None:
        state,data=find_component(home,profile)
        if data is None:return state
    if digest(data) in WINDOWS:
        backup=profile/'wine-version.dll.original'
        if not backup.exists():
            with backup.open('xb') as f:f.write(old)
        if backup.is_symlink() or digest(backup.read_bytes())!=WINE:raise ValueError("Original Wine file backup does not match.")
        with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as tmp:tmp.write(data)
        Path(tmp.name).replace(path)
        return 'installed'
    return "unrecognized"

def available(profile):
    path=profile/LIB
    try:
        return (not profile.is_symlink() and not path.is_symlink() and path.is_file()
                and path.resolve().is_relative_to(profile.resolve())
                and path.stat().st_size<=1048576 and digest(path.read_bytes()) in WINDOWS)
    except (OSError,RuntimeError):return False

def retry(base):
    import fcntl
    try:
        with (base/'game.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            return import_library(base/'ge',Path.home())
    except BlockingIOError:return 'busy'
    except (OSError,ValueError,RuntimeError):return 'unknown'
