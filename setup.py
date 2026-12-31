"""Import a local, trusted, working Wand Proton data directory. Never package that directory."""
import os, sys, subprocess, shutil, tempfile
from pathlib import Path
from library import BASE, STEAM, wand_app

def prepare(source,base=BASE,steam=STEAM):
    source=source.resolve(strict=True)
    dest=base/"ge"
    if not (steam/"steamapps").is_dir():raise ValueError("Native Steam library missing")
    if dest.exists() or dest.is_symlink():raise ValueError("Existing profile preserved. Use the installed profile or move it aside first.")
    if not wand_app(source) or (source/"pfx").is_symlink():raise ValueError("Choose the Proton data folder containing pfx and a complete Wand installation")
    if base.resolve().is_relative_to(source):raise ValueError("Source contains destination")
    base.mkdir(mode=0o700,parents=True,exist_ok=True)
    if base.is_symlink():raise ValueError("Use a local data folder")
    with tempfile.TemporaryDirectory(dir=base) as t:
        clone=Path(t)/"copy"
        subprocess.run(["/usr/bin/cp","-a","--reflink=auto","--",str(source),str(clone)],check=True)
        clone.chmod(0o700)
        target=clone/"pfx/drive_c/Program Files (x86)/Steam/steamapps"
        if not target.parent.resolve().is_relative_to(clone.resolve()):raise ValueError("Unexpected Steam path in prefix")
        target.parent.mkdir(parents=True,exist_ok=True)
        if target.is_symlink():target.unlink()
        if target.exists():raise ValueError("Unexpected steamapps directory. Use a dedicated Wand profile.")
        target.symlink_to(steam/"steamapps",target_is_directory=True)
        clone.rename(dest)

if __name__=="__main__":
    if os.geteuid()==0 or len(sys.argv)!=2:sys.exit("As the Deck user run python3 setup.py /path/to/working-wand-compatdata")
    os.umask(0o077)
    try:prepare(Path(sys.argv[1]).expanduser())
    except (ValueError,OSError,subprocess.CalledProcessError) as e:sys.exit(str(e))
    print("Wand profile copied. Reopen Wand Bridge to check setup.")
