"""Keep the local log directories present while Wand is open (Linux)."""
import ctypes, os, select, subprocess, sys
from pathlib import Path

def main():
    root=Path(os.environ["STEAM_COMPAT_DATA_PATH"])/"pfx/drive_c/users/steamuser/AppData/Local/Wand/logs/tophat"
    lib=ctypes.CDLL(None,use_errno=True)
    fd=lib.inotify_init1(os.O_CLOEXEC|os.O_NONBLOCK)
    def maintain():
        try:
            for folder in ("trace-rejections","replay-retention","metric-outbox/production"):
                (root/folder).mkdir(parents=True,exist_ok=True)
            if fd>=0:
                for directory in (root,root/"metric-outbox"):
                    lib.inotify_add_watch(fd,os.fsencode(directory),0x200|0x40)
        except OSError:
            pass
    maintain()
    child=subprocess.Popen(sys.argv[1:])
    try:
        while child.poll() is None:
            if fd>=0:
                if select.select([fd],[],[],1)[0]:os.read(fd,65536)
            else:
                try:child.wait(.25)
                except subprocess.TimeoutExpired:pass
            maintain()
        return child.returncode
    finally:
        if fd>=0:os.close(fd)

if __name__=="__main__":sys.exit(main())

