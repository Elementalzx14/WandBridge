"""Offline launch setting and session ownership checks."""
import asyncio, tempfile, unittest, os
from pathlib import Path
from unittest.mock import patch
import saved,library,panel,runtime

def config(body):
    for key in reversed(saved.KEY):body=f'"{key}"\n{{\n{body}\n}}'
    return body

class Verify(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        self.path=self.root/'userdata/123/config/localconfig.vdf'
        self.path.parent.mkdir(parents=True)
        self.cmd=library.command('774',self.root/'launch.py')

    def read(self,id=123):
        return saved.read(self.root,id,self.root,self.root,self.root)

    def test_exact_and_preserve(self):
        self.path.write_text(config('"774" { "LaunchOptions" "'+self.cmd+'" } "775" { "LaunchOptions" "mine" }'))
        original=self.path.read_bytes()
        self.assertEqual(self.read(),{'774':'bridge','775':'custom'})
        self.assertEqual(original,self.path.read_bytes())
        self.assertIsNone(self.read(777))
        self.assertIsNone(self.read('../123'))

    def test_malformed_or_duplicate_not_default(self):
        for text in ('','"apps" {}',config('"1" {"LaunchOptions" "one" "LaunchOptions" "two"}'),config('"1" {')):
            self.path.write_text(text)
            self.assertIsNone(self.read())

    def test_case_escaping_and_wrong_section(self):
        raw=config(r'// apps'+'\n'+r'"100" {"LAUNCHOPTIONS" "\"Launcher\" %command%" "cloud" {"LaunchOptions" "wrong"}}')
        self.assertEqual(saved.options(raw),{'100':'"Launcher" %command%'})

    def test_cache_invalidated_by_replacement(self):
        self.path.write_text(config('"774" {}'))
        self.assertEqual(self.read(),{})
        tmp=self.path.with_suffix('.tmp')
        tmp.write_text(config('"774" {"LaunchOptions" "'+self.cmd+'"}'))
        tmp.replace(self.path)
        self.assertEqual(self.read(),{'774':'bridge'})

    def test_many_titles(self):
        cmds=[library.command(str(i),self.root/'launch.py') for i in range(1,501)]
        self.path.write_text(config(''.join(f'"{i}" {{"LaunchOptions" "{cmd}"}}' for i,cmd in enumerate(cmds,1))))
        self.assertEqual(self.read(),{str(i):'bridge' for i in range(1,501)})

    def test_exclusive_client_identity(self):
        env=[b'WAND_BRIDGE_OWNER=marker',b'DISPLAY=:0',b'WINEPREFIX='+bytes(self.root)+b'/pfx/']
        def match(e):return runtime.belongs_to_client('CrBrowserMain',b'C:\\Wand.exe',e,self.root,':0','marker')
        self.assertTrue(match(env))
        for i in range(3):self.assertFalse(match(env[:i]+env[i+1:]))
        self.assertFalse(runtime.belongs_to_client('CrBrowserMain',b'C:\\other.exe',env,self.root,':0','marker'))

    def test_different_active_title(self):
        with patch.object(panel,'session',return_value=dict(session='abc',app='111',window=True)):
            for op in ('status','select','change','start','stop','continue','resume'):
                self.assertEqual(asyncio.run(panel.invoke(dict(op=op,session='abc',playing=222)))['phase'],'other')

    def test_stale_record_does_not_stop_active_game(self):
        path=self.root/'state.json'
        import json
        path.write_text(json.dumps(dict(pid=987654321,prefix=str(self.root/'ge'),session='marker')))
        with patch.object(runtime,'BASE',self.root),patch.object(runtime,'STATE',path),patch.object(runtime,'game_pids',return_value=[123]) as games,patch.object(runtime,'stop_client',return_value=False) as stop:
            self.assertFalse(runtime.retire_stale(':0'))
            stop.assert_not_called()
            games.return_value=[]
            self.assertTrue(runtime.retire_stale(':0'))
            self.assertFalse(path.exists())
            stop.assert_called_once()

