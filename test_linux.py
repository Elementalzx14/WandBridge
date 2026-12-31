import asyncio,os,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
import main,linux_controls as api

class Native(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        self.game=api.Provider(123,self.base)
        self.controls={'High contrast':False,'Auto run':True}
        self.tick()
        self.change=dict(playing=123,op='change',name='High contrast',value=True,confirm=True,session=self.status()['session'])
    def tick(self):
        return self.game.tick(self.controls,single_player=True)
    def status(self,app=123):
        return api.invoke(self.base,dict(op='status',playing=app))
    def test_round_trip(self):
        api.invoke(self.base,self.change)
        self.assertFalse(self.status()['items'][0]['checked'])
        name,value=self.tick()
        self.controls[name]=value
        self.assertIsNone(self.tick())
        self.assertTrue(self.status()['items'][0]['checked'])
    def test_portable_without_wand(self):
        p=main.Plugin()
        p._panel_lock=asyncio.Lock()
        p._error=''
        with patch.object(main,'BASE',self.base),patch.object(os,'geteuid',return_value=1000,create=True):
            self.assertEqual(asyncio.run(p.controls(dict(op='status',playing=123)))['phase'],'linux')
            self.assertEqual(asyncio.run(p.controls(self.change))['phase'],'linux')
            self.assertEqual(self.tick(),('High contrast',True))
    def test_multiple_games(self):
        other=api.Provider(777,self.base)
        other.tick({'Hints':True},single_player=True)
        self.assertEqual(self.status(777)['items'][0]['name'],'Hints')
        api.invoke(self.base,dict(self.change,playing=777))
        self.assertIsNone(other.tick({'Hints':True},single_player=True))
        self.assertIsNone(self.tick())
    def test_stale_session(self):
        api.invoke(self.base,self.change)
        self.game=api.Provider(123,self.base)
        self.assertIsNone(self.tick())
        self.assertEqual(api.invoke(self.base,self.change)['phase'],'idle')
    def test_pending_request_preserved(self):
        api.invoke(self.base,self.change)
        api.invoke(self.base,dict(self.change,name='Auto run',value=False))
        self.assertEqual(self.tick(),('High contrast',True))
    def test_multiplayer_closes(self):
        api.invoke(self.base,self.change)
        self.assertIsNone(self.game.tick(self.controls,single_player=False))
        self.assertIsNone(self.status())
        self.assertIsNone(self.tick())
    def test_untrusted_request(self):
        for extra in [dict(confirm=False),dict(value=1),dict(playing=0),dict(playing='../'),dict(name='unknown'),dict(session='linux-xx'),dict(op='start')]:
            self.assertEqual(api.invoke(self.base,dict(self.change,**extra))['phase'],'idle')
            self.assertIsNone(self.tick())
    def test_expired(self):
        api.invoke(self.base,self.change)
        with patch.object(api.time,'time',return_value=time.time()+10):
            self.assertIsNone(self.status())
            self.assertIsNone(self.tick())
    def test_unknown_game(self):
        self.assertIsNone(self.status(333))
        self.assertFalse((self.base/'native-333').exists())
    def test_invalid_state(self):
        for raw in ['*','[]','{}','x'*16385]:
            (self.game.root/'state.json').write_text(raw)
            self.assertIsNone(self.status())
    def test_invalid_controls(self):
        for controls in [{},{'x':1},{'x':None},{'a\nb':True},{'a'*49:True},{str(i):True for i in range(33)}]:
            self.assertFalse(api.valid_controls(controls))
    def test_no_compatibility_changes(self):
        root=Path(__file__).parent
        for n in ['src/index.tsx','src/options.ts','steam-bridge.py']:
            text=(root/n).read_text(encoding='utf8')
            for marker in ['SpecifyCompatTool','SpecifyGlobalCompatTool','argv[i]=str(ge)','argv[idx]=str(sniper)']:
                self.assertNotIn(marker,text)
if __name__=='__main__':unittest.main()
