"""Build allowlisted, reproducible archives from this directory."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo
import hashlib, io, json, re

root=Path(__file__).resolve().parent
version=json.loads((root/"package.json").read_bytes())["version"]
stem="WandBridge-"+version
def read(n):
    f=root/('GUIDE.md' if n=='README.md' and (root/'GUIDE.md').is_file() else n)
    if not f.resolve().is_relative_to(root) or f.is_symlink():raise ValueError(n)
    return f.read_bytes().removeprefix(b'\xef\xbb\xbf')
def archive(files):
    out=io.BytesIO()
    with ZipFile(out,'w',ZIP_DEFLATED) as z:
        for name,data in sorted(files.items()):
            info=ZipInfo(name)
            info.create_system=3
            info.external_attr=(0o100755 if name.endswith('.sh') else 0o100644)<<16
            if name.endswith('.py'):compile(data,name,'exec')
            z.writestr(info,data,compress_type=ZIP_DEFLATED)
    with ZipFile(out) as z:
        assert z.testzip() is None
        assert set(z.namelist())==set(files)
    return out.getvalue()
runtime='linux_controls.py saved.py guard.py signin.py compatibility.py installer.py onboarding.py plugin.json package.json dist/index.js library.py main.py launch.py runtime.py panel.py steam-bridge.py controls.js keep-outbox.py README.md'.split()
tester='Export-WandBridge.ps1 Import-Wand.sh README.md TESTING.md setup.py library.py'.split()
source=set(runtime+tester+'src/index.tsx src/options.ts test_linux.py test_saved.py test_options.cjs package-lock.json rollup.config.js tsconfig.json test_installer.py test_bridge.py test_controls.cjs package_release.py'.split())
payload={n:read(n) for n in source}
for n,data in payload.items():
    if re.search(rb'192[.]168[.]\d+[.]\d+|[a-z]:[\\/]Users[\\/](?!steamuser/)|[\w.-]+@(?:gmail|yahoo)[.]com|BEGIN [A-Z ]*PRIVATE KEY|/home/[a-z0-9_-]+/',data,re.I):
        raise ValueError(n)
plugin=archive({'Wand Bridge/'+n:payload[n] for n in runtime})
kits={'Decky':plugin,'testers':archive({**{n:payload[n] for n in tester},'Wand-Bridge-Decky.zip':plugin}),
      'source':archive({stem+'/'+n:payload[n] for n in source})}
for name,data in kits.items():
    dest=root.parent/(stem+'-'+name+'.zip')
    dest.write_bytes(data)
    print(dest.name,len(data),hashlib.sha256(data).hexdigest())
