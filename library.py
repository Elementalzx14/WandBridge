"""Discover the current user's Steam installation and installed manifests."""
import os, re, shlex
from pathlib import Path

HOME = Path.home()
BASE = HOME / ".local/share/wand-bridge"

def steam_root(home):
    roots = [home/".local/share/Steam", home/".steam/root", home/".steam/steam"]
    return next((p.resolve() for p in roots if (p/"steamapps").is_dir()), roots[0])

STEAM = steam_root(HOME)
WIN = BASE/"ge/pfx/drive_c/Program Files (x86)/Steam"

def wand_app(prefix):
    folder = prefix/"pfx/drive_c/users/steamuser/AppData/Local/Wand"
    versions = {}
    for p in folder.glob("app-*/Wand.exe"):
        version = p.parent.name[4:]
        if re.fullmatch(r"[0-9]{1,8}(?:\.[0-9]{1,8}){1,4}",version) and p.is_file() and (p.parent/"resources/app.asar").is_file():
            versions[tuple(map(int, version.split(".")))] = p
    return versions[max(versions)] if versions else None

def libraries(steam):
    libs = [steam.resolve()]
    for file in (steam/"steamapps/libraryfolders.vdf", steam/"config/libraryfolders.vdf"):
        try:
            data = file.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for item in re.findall(r'"(?:path|\d+)"\s*"([^"]+)"',data,re.I):
            try:
                if not Path(item).is_absolute():continue
                path = Path(item).resolve()
                if path not in libs and (path/"steamapps").is_dir():
                    libs.append(path)
            except (OSError, RuntimeError, ValueError):
                continue
    return libs

def games(steam=STEAM):
    seen=set()
    for lib in libraries(steam):
        for f in sorted((lib/"steamapps").glob("appmanifest_*.acf")):
            try:
                if f.stat().st_size > 4194304: continue
                d={}
                for k,v in re.findall(r'"(appid|name|installdir|stateflags)"\s*"((?:\\.|[^"\\])*)"',f.read_text(encoding="utf-8", errors="replace"),re.I):
                    d.setdefault(k.lower(), v.replace('\\"','"'))
                a,folder=d.get("appid",""),d.get("installdir","")
                if not re.fullmatch(r'[1-9][0-9]{0,9}',a) or int(a)>4294967295 or a in seen or f.stem!="appmanifest_"+a: continue
                if not folder or folder in (".","..") or any(c in folder for c in "/\\:\0"):continue
                root=f.parent/"common"/folder
                if not root.is_dir():continue
                if d.get("name","").startswith(("Proton ","Steam Linux Runtime","Steamworks Common")):continue
                seen.add(a)
                yield a,d,root
            except (OSError,ValueError):
                continue

def native_launch(app, argv, steam=STEAM):
    """Only accept a directly launched Linux executable in this game's install tree."""
    try:
        if not argv or any(Path(a).name.casefold() in ('proton','wine','wine64','wine-preloader') or a.lower().endswith('.exe') for a in argv):
            return False
        index=0
        wrappers={'steam-launch-wrapper','reaper','_v2-entry-point','run','pressure-vessel-wrap'}
        while index<len(argv) and Path(argv[index]).name in wrappers:
            index=argv.index('--',index+1)+1
        if index>=len(argv):return False
        root=next((p for i,_,p in games(steam) if i==app),None)
        if root is None:return False
        target=Path(argv[index]).resolve(strict=True)
        if not target.is_relative_to(root.resolve(strict=True)) or not target.is_file() or not os.access(target,os.X_OK):
            return False
        with target.open('rb') as f:header=f.read(20)
        return len(header)==20 and header[:4]==b'\x7fELF' and header[5]==1 and header[16:18] in (b'\x02\x00',b'\x03\x00')
    except (OSError,ValueError,RuntimeError):return False

def previous_native(status, stamp, steam, base):
    """Recover a recent missed launch after updating. Never execute log text."""
    import time
    match=re.fullmatch(r'(\d\d:\d\d)  ([1-9]\d{0,9}) - Unrecognized launch command\. Launching normally\.',status)
    if not match or not 0<=time.time()-stamp<=3600:return False
    app=match[2]
    try:
        log=steam/'logs/gameprocess_log.txt'
        if log.is_symlink() or not log.is_file():return False
        with log.open('rb') as f:
            f.seek(max(0,os.fstat(f.fileno()).st_size-524288))
            rows=f.read(524288).decode('utf8','replace').splitlines()
        for row in reversed(rows):
            if 'launch.py' not in row:continue
            head,_,tail=row.partition(str(base/'launch.py'))
            if not tail or match[1]+':' not in head:return False
            text=tail.strip()
            try:args=shlex.split(text)
            except ValueError:
                if text[-1:] not in ("'",'"'):return False
                args=shlex.split(text[:-1])
            if not args or args[0]!=app or len(args)<2:return False
            return native_launch(app,args[1:],steam)
    except (OSError,ValueError,RuntimeError):pass
    return False

def command(app, script):
    if not re.fullmatch('[1-9][0-9]{0,9}',app):raise ValueError("Invalid AppID")
    return "/usr/bin/python3 "+shlex.quote(str(script))+" "+app+" %command%"
