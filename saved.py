"""Read just the per-game launch options from Steam's active local configuration."""
import re
from functools import lru_cache

TOKEN=re.compile(r'\s+|//[^\n]*|[{}]|"(?:[^"\\]|\\.)*"|[^\s{}"]+')
KEY=('userlocalconfigstore','software','valve','steam','apps')

def options(text):
    stack=[]
    key=None
    found=False
    result={}
    pos=0
    for m in TOKEN.finditer(text):
        if m.start()!=pos:raise ValueError()
        pos=m.end()
        t=m[0]
        if t.isspace() or t.startswith('//'):continue
        if t=='{':
            if key is None:raise ValueError()
            stack.append(key)
            if tuple(stack)==KEY:found=True
            key=None
        elif t=='}':
            if not stack or key is not None:raise ValueError()
            stack.pop()
        else:
            word=re.sub(r'\\(["\\])',r'\1',t[1:-1]) if t.startswith('"') else t
            if key is None:key=word.casefold()
            else:
                if key=='launchoptions' and len(stack)==6 and tuple(stack[:-1])==KEY and stack[-1].isdecimal():
                    if stack[-1] in result:raise ValueError()
                    result[stack[-1]]=word
                key=None
    if pos!=len(text) or key is not None or stack or not found:raise ValueError()
    return result

def signature(p):
    s=p.stat()
    if s.st_size>32*1024*1024 or not s.st_size:raise ValueError()
    return s.st_ino,s.st_size,s.st_mtime_ns

@lru_cache(maxsize=2)
def snapshot(path,stamp,base,code,home):
    data=options(path.read_text(encoding='utf-8-sig'))
    if signature(path)!=stamp:raise ValueError()
    from shlex import quote
    result={}
    for i,value in data.items():
        if not value:continue
        cmd='/usr/bin/python3 '+quote(str(base/'launch.py'))+' '+i+' %command%'
        old=('/usr/bin/python3 '+quote(str(home/'WandDeck-Test/steam-bridge.py'))+' '+i+' %command%',
             '/usr/bin/python3 "'+str(code/'steam-bridge.py')+'" '+i+' %command%')
        result[i]='bridge' if value==cmd else 'legacy' if value in old else 'custom'
    return result

def read(steam,account,base,code,home):
    if type(account)!=int or not 0<account<2**32:return None
    path=steam/'userdata'/str(account)/'config/localconfig.vdf'
    try:
        if path.is_symlink() or not path.resolve().is_relative_to((steam/'userdata').resolve()):return None
        return snapshot(path,signature(path),base,code,home)
    except (OSError,ValueError,RuntimeError):return None

