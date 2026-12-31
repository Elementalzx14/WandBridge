"""Offline safety and recovery tests. No installers, shell scripts or network requests."""
import asyncio, hashlib, json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import installer as ins, onboarding as ob, main

class Setup(unittest.TestCase):
    def setUp(self):
        work=tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.base=Path(work.name)
        self.cache=self.base/'cache'
        self.target=self.base/'ge'
        patches=patch.multiple(ins,BASE=self.base,TARGET=self.target,CACHE=self.cache,STATUS=self.base/'install.json')
        patches.start()
        self.addCleanup(patches.stop)

    def test_pinned_sources(self):
        self.assertEqual(len(ins.FILES),5)
        for k,(url,digest) in ins.FILES.items():
            self.assertTrue(url.startswith("https://"))
            self.assertRegex(digest,r"^[0-9a-f]{64}$")
            self.assertNotIn('..',k)

    def test_reject_bad_download(self):
        def network(args,**kw):Path(args[-2]).write_bytes(b'bad')
        with patch.object(ins,'run',side_effect=network):
            with self.assertRaises(ins.SetupError):ins.download("Wand-12.82.0.exe")
        self.assertEqual(list(self.cache.iterdir()),[])

    def test_resume_verified_files_only(self):
        data=b'valid'
        name='fixture/test.bin'
        info=('https://example.invalid/file',hashlib.sha256(data).hexdigest())
        file=self.cache/name
        file.parent.mkdir(parents=True)
        file.write_bytes(b'stale')
        def network(args,**kw):Path(args[-2]).write_bytes(data)
        with patch.dict(ins.FILES,{name:info}),patch.object(ins,'run',side_effect=network) as fetch:
            self.assertEqual(ins.download(name).read_bytes(),data)
            self.assertEqual(ins.download(name),file)
            self.assertEqual(fetch.call_count,1)

    def test_incomplete_profile_preserved(self):
        self.target.mkdir()
        p=self.target/'existing'
        p.write_bytes(b'kept')
        with self.assertRaises(ins.SetupError):ins.install()
        self.assertEqual(p.read_bytes(),b'kept')

    def test_installed_profile_is_idempotent(self):
        self.target.mkdir()
        with patch.object(ins,'wand_app',return_value=True),patch.object(ins,'run') as run:
            ins.install()
            run.assert_not_called()
            self.assertEqual(json.loads(ins.STATUS.read_text())['phase'],'done')

    def test_missing_profile(self):
        self.assertEqual(ob.state(self.base)['phase'],'new')

    def test_previous_profile_component_is_read_only(self):
        import compatibility as c
        old=self.base/'WandDeck-Test/ge'/c.LIB
        old.parent.mkdir(parents=True)
        old.write_bytes(b'fixture')
        with patch.object(c,'WINDOWS',{c.digest(b'fixture')}),patch.object(c,'media_file') as media:
            self.assertEqual(c.find_component(self.base,self.base),('installed',b'fixture'))
            media.assert_not_called()
        self.assertEqual(old.read_bytes(),b'fixture')
        self.assertFalse(self.target.exists())
        self.assertEqual(ob.state(self.base)['phase'],'new')

    def test_interrupted(self):
        ins.status('Interrupted',52)
        data=json.loads(ins.STATUS.read_text())
        data['pid']=987654321
        ins.STATUS.write_text(json.dumps(data))
        self.assertEqual(ob.state(self.base)['phase'],'error')

    def test_existing_job(self):
        with patch.object(ob.os,'geteuid',return_value=1000,create=True),patch.object(ob.os,'getuid',return_value=self.base.stat().st_uid,create=True),patch.object(ob,'state',return_value={'phase':'running'}),patch.object(ob.subprocess,'run') as run:
            self.assertEqual(ob.start(self.base,self.base)['phase'],'running')
            run.assert_not_called()

    def test_no_root_install(self):
        with patch.object(ob.os,'geteuid',return_value=0,create=True):
            with self.assertRaises(PermissionError):ob.start(self.base,self.base)

    def test_no_download_without_component(self):
        (self.base/'steamapps').mkdir()
        with patch.object(ins,'STEAM',self.base),patch.object(ins.shutil,'disk_usage') as space,patch.object(ins.shutil,'which',return_value=True),patch.object(ins,'find_component') as lookup,patch.object(ins,'tool_install') as run,patch.object(ins,'download') as download:
            space.return_value.free=15*1024**3
            for result in ('missing','unrecognized','media','multiple','reader','space'):
                lookup.return_value=result,None
                with self.assertRaises(ins.SetupError):ins.install()
            run.assert_not_called()
            download.assert_not_called()
            self.assertFalse(self.target.exists())

    def test_multiple_images(self):
        import compatibility as c
        for name in ('first.iso','second.ISO'):(self.base/name).touch()
        self.assertEqual(c.media_file(self.base,self.base),('multiple',None))

    def test_abort_low_space(self):
        (self.base/'steamapps').mkdir()
        with patch.object(ins,'STEAM',self.base),patch.object(ins.shutil,'disk_usage') as space,patch.object(ins,'tool_install') as run:
            space.return_value.free=12
            with self.assertRaises(ins.SetupError):ins.install()
            run.assert_not_called()

    def test_component_import(self):
        import compatibility as c
        path=self.target/c.LIB
        path.parent.mkdir(parents=True)
        src=self.base/'Downloads/WandBridge/version.dll'
        src.parent.mkdir(parents=True)
        with patch.multiple(c,WINE=c.digest(b'wine'),WINDOWS={c.digest(b'windows')}):
            path.write_bytes(b'wine')
            self.assertFalse(c.available(self.target))
            self.assertEqual(c.import_library(self.target,self.base),'missing')
            src.write_bytes(b'bad')
            self.assertEqual(c.import_library(self.target,self.base),'unrecognized')
            self.assertEqual(path.read_bytes(),b'wine')
            src.write_bytes(b'windows')
            for _ in range(2):
                self.assertEqual(c.import_library(self.target,self.base),'installed')
                self.assertTrue(c.available(self.target))
                self.assertEqual((self.target/'wine-version.dll.original').read_bytes(),b'wine')
            path.write_bytes(b'custom')
            self.assertEqual(c.import_library(self.target,self.base),'unknown')
            self.assertEqual(path.read_bytes(),b'custom')

    def test_invalid_media_preserves_wine(self):
        import compatibility as c
        path=self.target/c.LIB
        path.parent.mkdir(parents=True)
        path.write_bytes(b'wine')
        src=self.base/'Downloads/WandBridge/Windows.iso'
        src.parent.mkdir(parents=True)
        src.write_bytes(b'invalid')
        with patch.object(c,'WINE',c.digest(b'wine')),patch.object(c,'media_file',side_effect=OSError()):
            self.assertEqual(c.import_library(self.target,self.base),'media')
            self.assertEqual(path.read_bytes(),b'wine')

    def test_media_size_guard(self):
        import compatibility as c
        (self.base/'Windows.iso').write_bytes(b'fixture')
        self.target.mkdir()
        with patch.object(c.shutil,'disk_usage') as usage,patch.object(c,'extract') as extract:
            usage.return_value.free=100
            with patch.object(Path,'is_file',lambda p:p.name in ('Windows.iso','7z')):
                self.assertEqual(c.media_file(self.base,self.target),('space',None))
            extract.assert_not_called()

    def test_concurrent_packages(self):
        import threading
        barrier=threading.Barrier(2,timeout=3)
        calls=[]
        def fetch(key):
            calls.append(key)
            barrier.wait()
        with patch.object(ins,'download',side_effect=fetch):
            ins.packages()
        self.assertCountEqual(calls,list(ins.PACKAGES))
        self.assertEqual(json.loads(ins.STATUS.read_text())['percent'],36)

    def test_failed_package_blocks_profile(self):
        (self.base/'steamapps').mkdir()
        with patch.object(ins,'STEAM',self.base),patch.object(ins.shutil,'disk_usage') as space,patch.object(ins.shutil,'which',return_value=True),patch.object(ins,'find_component',return_value=('installed',b'data')),patch.object(ins,'tool_install'),patch.object(ins,'download',side_effect=ins.SetupError('verification failed')),patch.object(ins,'workspace') as workspace:
            space.return_value.free=15*1024**3
            with self.assertRaisesRegex(ins.SetupError,'verification failed'):ins.install()
            workspace.assert_not_called()

    def test_winetricks_monitor(self):
        log=self.base/'install.log'
        log.write_bytes(b'Executing wine ndp48-x86-x64-allos-enu.exe\n')
        poll=ins.net_monitor()
        poll()
        self.assertFalse(ins.STATUS.exists())
        def append(data):
            with log.open('ab') as f:f.write(data)
            poll()
            return json.loads(ins.STATUS.read_text())
        self.assertEqual(append(b'Executing load_dotnet40\n')['percent'],54)
        self.assertEqual(append(b'Executing wine dotNetFx40_')['percent'],54)
        self.assertEqual(append(b'Full_x86_x64.exe /q\n')['percent'],56)
        self.assertEqual(append(b'Executing wine NDP48-x86-x64-AllOS-ENU.exe /q\n')['percent'],66)
        self.assertEqual(append(b'Executing load_dotnet40\nprivate-text\n')['percent'],66)
        self.assertNotIn('private-text',ins.STATUS.read_text())
        self.assertEqual(append(b'Executing load_win10\n')['percent'],72)
        before=ins.STATUS.read_bytes()
        poll()
        self.assertEqual(ins.STATUS.read_bytes(),before)

    def test_silent_net(self):
        ins.status('Preparing .NET Framework',52)
        before=ins.STATUS.read_bytes()
        ins.net_monitor()()
        self.assertEqual(ins.STATUS.read_bytes(),before)
        self.assertIsNone(ins.net_event(b'warning ndp48-x86-x64-allos-enu.exe'))

    def test_reopened_clock(self):
        info=dict(started=10,updated=100)
        for now,total,silent in [(121,111,21),(213,203,113),(5,0,0)]:
            current=ob.timing(info,now)
            self.assertEqual((current['elapsed'],current['quiet']),(total,silent))

    def test_monitored_subprocess(self):
        from unittest.mock import Mock
        poll=Mock()
        with patch.object(ins.subprocess,'Popen') as p:
            p.return_value.wait.side_effect=[ins.subprocess.TimeoutExpired('fixture',2),0]
            ins.run(['fixture'],monitor=poll)
            self.assertEqual(poll.call_count,2)
            self.assertEqual(p.return_value.wait.call_args.kwargs['timeout'],2)


if __name__=="__main__":unittest.main()
