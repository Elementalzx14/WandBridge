"""Stable entrypoint retained after Decky uninstall so Steam launch options still work."""
from pathlib import Path
import os,sys

def launch(argv):
    if len(argv)<2:return 2
    try:
        root=Path(__file__).resolve().parent
        plugin=Path((root/"plugin-path").read_text())
        if (plugin.is_absolute() and (root/"ge/pfx").is_dir() and
                all((plugin/f).is_file() for f in ("steam-bridge.py","guard.py","keep-outbox.py","runtime.py","library.py","controls.js","panel.py"))):
            os.execv(sys.executable,[sys.executable,str(plugin/"steam-bridge.py"),*argv])
    except (OSError,ValueError):pass
    os.execvp(argv[1],argv[1:])

if __name__=="__main__":sys.exit(launch(sys.argv[1:]))
