"""Offline regression tests. No Steam account, game, or trainer is used."""
import os, sys, tempfile, importlib.util, unittest, types, json, shlex, asyncio
from pathlib import Path
from unittest.mock import patch
import library, launch, setup, main, panel

def load_launcher():
    spec=importlib.util.spec_from_file_location("bridge", Path(__file__).with_name("steam-bridge.py"))
    mod=importlib.util.module_from_spec(spec)
    if os.name=="nt":
        with patch.dict(sys.modules,fcntl=types.SimpleNamespace()):spec.loader.exec_module(mod)
    else:spec.loader.exec_module(mod)
    return mod

bridge=load_launcher()

class Fixtures(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home=Path(d.name)/"Test user"
        self.root=self.home/".local/share/Steam"
        self.apps=self.root/"steamapps"
        self.apps.mkdir(parents=True)
    def add(self,i,name,folder="Folder",root=None):
        apps=(root or self.root)/'steamapps'
        (apps/'common'/folder).mkdir(parents=True,exist_ok=True)
        (apps/f'appmanifest_{i}.acf').write_text(f'"AppState" {{ "appID" "{i}" "Name" "{name}" "installdir" "{folder}" }}',encoding="utf8")
    def seed(self,version):
        f=self.home/f'pfx/drive_c/users/steamuser/AppData/Local/Wand/app-{version}/Wand.exe'
        (f.parent/'resources').mkdir(parents=True)
        (f.parent/'resources/app.asar').touch()
        f.touch()
        return f
    def test_alternate_username(self):
        self.assertEqual(library.steam_root(self.home),self.root.resolve())
    def test_unseen_titles_without_proton_prefix(self):
        self.add(998701,"Météore 雪")
        self.assertEqual(next(library.games(self.root))[1]['name'],"Météore 雪")
    def test_nested_executable(self):
        self.add(88771,'Deep folder')
        f=self.apps/'common/Folder/Win/Binaries/x64/test.EXE'
        f.parent.mkdir(parents=True)
        f.touch()
        self.assertEqual(len(list(library.games(self.root))),1)
    def test_external_and_duplicate(self):
        ext=self.home/'Storage Card'
        self.add(11331,'A')
        self.add(11331,'Duplicate',root=ext)
        self.add(11332,'B',root=ext)
        (self.apps/'libraryfolders.vdf').write_text(f'"path" "{ext.as_posix()}"\n"path" "/missing/card"')
        self.assertEqual([a for a,_,_ in library.games(self.root)],['11331','11332'])
    def test_invalid_and_traversal(self):
        self.add(77,'Proton 100')
        for i,folder in [(1,'..'),(2,'../../escape'),(3,'a/b'),(4,'folder')]:
            a=i if i!=4 else 12
            (self.apps/f'appmanifest_{i}.acf').write_text(f'"appid" "{a}" "installdir" "{folder}"')
        self.assertEqual(list(library.games(self.root)),[])
    def test_large_library(self):
        for i in range(12000,13000):self.add(i,str(i))
        self.assertEqual(len(list(library.games(self.root))),1000)
    def test_numeric_versions(self):
        self.seed('9.9')
        latest=self.seed('10.12.8')
        self.seed('99.0').unlink()
        self.seed('beta')
        self.assertEqual(library.wand_app(self.home),latest)
    def test_keep_existing_profile(self):
        self.seed('12.1')
        (self.root/'ge').mkdir()
        with self.assertRaises(ValueError):setup.prepare(self.home,self.root,self.root)
    def test_quoted_path(self):
        f=self.home/"quote's here/launch.py"
        self.assertEqual(shlex.split(library.command("1002",f))[1],str(f))
        with self.assertRaises(ValueError):library.command("42 && echo",f)
    def test_missing_settings(self):
        with patch.object(launch,'__file__',str(self.home/'launch.py')),patch.object(os,'execvp') as call:
            launch.launch(['123','steam-wrapper','game name', '--x'])
            call.assert_called_once_with('steam-wrapper',['steam-wrapper','game name','--x'])
    def test_passthrough(self):
        args=['steam-runtime','game name','--foo=x y']
        for env in ['12345','65432']:
            with patch.dict(os.environ,SteamAppId=env),patch.object(sys,'argv',['launcher','12345',*args]),patch.object(bridge,'base',self.home),patch.object(os,'execvp',side_effect=SystemExit()) as call:
                with self.assertRaises(SystemExit):bridge.main()
                call.assert_called_once_with(args[0],args)
    def test_proton_detection(self):
        p=self.home/'tool with spaces/proton'
        p.parent.mkdir(parents=True)
        p.touch(mode=0o755)
        self.assertIsNone(bridge.locate([str(p),'run']))
        (p.parent/'version').touch()
        self.assertEqual(bridge.locate(['outer',str(p),'waitforexitandrun','x']),1)
        self.assertIsNone(bridge.locate([str(p),'version']))
    def test_idle_and_bad_state(self):
        f=self.home/'bad.json'
        for bad in ['{', '{}','null','{"pid":"bad"}']:
            f.write_text(bad)
            with patch.object(panel,'STATE',f):
                self.assertEqual(asyncio.run(panel.invoke({'op':'status'}))['phase'],'idle')
    def test_session_change(self):
        with patch.object(panel,'session',return_value={'app':'333','session':'abc'}):
            self.assertEqual(asyncio.run(panel.invoke({'op':'start','session':'old'}))['phase'],'waiting')
    def test_private_window(self):
        with patch.object(panel,'session',return_value={'app':'334','session':'xyz','window':True}):
            self.assertEqual(asyncio.run(panel.invoke({'op':'status'}))['phase'],'window')
    def test_wrapped_proton_reaches_game(self):
        from unittest.mock import MagicMock
        tool=self.home/'GE-Proton10-25/proton'
        tool.parent.mkdir(parents=True,exist_ok=True)
        tool.touch(mode=0o755)
        (tool.parent/'version').touch()
        self.seed('12.82.0')
        env={'SteamAppId':'987654','DISPLAY':':1'}
        args=['bridge','987654','wrapper',str(tool),'waitforexitandrun','title.exe']
        with patch.dict(os.environ,env),patch.object(sys,'argv',args),patch.object(bridge,'base',self.home),patch.object(bridge,'seed',self.home),patch.object(bridge,'environment',return_value=self.home),patch.object(bridge,'wand_app',return_value=tool),patch.object(bridge.shutil,'which',return_value=None),patch.object(bridge,'fcntl',MagicMock()),patch.object(bridge.os,'access',return_value=True),patch.object(bridge,'run_shared',return_value=0) as dispatch:
            self.assertEqual(bridge.main(),0)
            self.assertEqual(dispatch.call_args.args[0][-3:],[str(tool),'waitforexitandrun','title.exe'])
    def test_live_window_is_independent_of_private_mode(self):
        p=main.Plugin()
        p._error=''
        with patch.object(main,'BASE',self.home),patch.object(os,'geteuid',return_value=1000,create=True):
            for enabled in (True,False):
                self.assertEqual(asyncio.run(p.show_client(enabled)),enabled)
                self.assertEqual((self.home/'show-client').exists(),enabled)
                self.assertFalse((self.home/'window-mode').exists())
            with self.assertRaises(ValueError):asyncio.run(p.show_client('true'))

    def test_window_manager_restores_only_its_own_window(self):
        from unittest.mock import MagicMock
        child=MagicMock()
        child.poll.side_effect=[None,None,0]
        def tick(timeout):
            (self.home/'show-client').touch()
            raise bridge.subprocess.TimeoutExpired('mock',timeout)
        child.wait.side_effect=tick
        actions=[]
        def x(cmd,**kw):
            actions.append(cmd[1:])
            value={'search':'101\n102','getwindowpid':'42' if cmd[-1]=='101' else '43'}.get(cmd[1],'')
            return types.SimpleNamespace(returncode=0,stdout=value)
        def procfile(p):
            return b'WINEPREFIX='+bytes(self.home)+b'/pfx/' if p.name=='environ' else b'C:\\Wand.exe'
        with patch.object(bridge,'base',self.home),patch.object(bridge.subprocess,'Popen',return_value=child),patch.object(bridge.subprocess,'run',side_effect=x),patch.object(bridge.time,'monotonic',side_effect=[0,10,11]),patch.object(Path,'is_file',return_value=True),patch.object(Path,'read_text',lambda p:'CrBrowserMain' if p.parent.name=='42' else 'Other'),patch.object(Path,'read_bytes',procfile):
            bridge.run_shared(['mock'],self.home)
        self.assertIn(['windowunmap','101'],actions)
        self.assertIn(['windowmap','101'],actions)
        self.assertIn(['windowactivate','101'],actions)
        self.assertNotIn(['windowunmap','102'],actions)


    def test_desktop_menu_roundtrip(self):
        import signin
        code=Path(self.home.anchor)/'plugins/Wand Bridge'
        folder=self.home/'.local/share/applications'
        with patch.object(os,'getuid',return_value=self.home.stat().st_uid,create=True):
            for _ in range(2):self.assertTrue(signin.menu(self.home,code,True))
            files=list(folder.iterdir())
            self.assertEqual(len(files),1)
            rows=files[0].read_text().splitlines()
            self.assertEqual(rows[0],'[Desktop Entry]')
            self.assertIn(f'Exec=/usr/bin/python3 -I "{code.as_posix()}/signin.py" --desktop',rows)
            self.assertNotIn('debugging',str(rows))
            self.assertFalse(signin.menu(self.home,code,False))
            self.assertFalse(files[0].exists())

    def test_desktop_conflict_preserved(self):
        import signin
        target=self.home/'.local/share/applications/wand-bridge-signin.desktop'
        target.parent.mkdir(parents=True)
        target.write_text('mine')
        with patch.object(os,'getuid',return_value=self.home.stat().st_uid,create=True):
            for enable in (True,False):
                with self.assertRaises(FileExistsError):signin.menu(self.home,Path(self.home.anchor)/'plugins/Wand Bridge',enable)
        self.assertEqual(target.read_text(),'mine')

    def test_unsafe_desktop_path_refused(self):
        import signin
        for name in ('%f','bad"quote','$test','command;'):
            with self.assertRaises(ValueError):signin.entry(Path(self.home.anchor)/'plugins'/name)

    def test_status_or_stale_request_cannot_switch(self):
        state=dict(app='123',session='live',window=True)
        with patch.object(panel,'BASE',self.home),patch.object(panel,'session',return_value=state),patch.dict(sys.modules,aiohttp=types.SimpleNamespace()),patch.object(os,'access',return_value=True):
            def request(op,session='live'):
                return asyncio.run(panel.invoke(dict(op=op,session=session)))
            self.assertEqual(request('resume')['phase'],'window')
            f=self.home/'resume-controls'
            self.assertFalse(f.exists())
            (self.home/'private-exited').write_text('live')
            self.assertEqual(request('resume','old')['phase'],'waiting')
            self.assertTrue(request('status')['canResume'])
            self.assertFalse(f.exists())
            request('resume')
            self.assertEqual(f.read_text(),'live')

    def test_no_resume_after_game_exit(self):
        from unittest.mock import MagicMock
        game=MagicMock()
        game.poll.return_value=0
        with patch.object(bridge,'base',self.home):
            self.assertFalse(bridge.await_controls(game,MagicMock(),'session'))

    def test_never_launch_game_twice(self):
        from unittest.mock import MagicMock
        from contextlib import ExitStack
        tool=self.home/'GE-Proton10-25/proton'
        tool.parent.mkdir()
        tool.touch(mode=0o755)
        (tool.parent/'version').touch()
        flag=self.home/'window-mode'
        flag.touch()
        game,private,control=MagicMock(),MagicMock(),MagicMock()
        game.poll.return_value=None
        private.poll.side_effect=[None,0]
        control.poll.return_value=0
        (self.home/'resume-controls').write_text('old')
        def tick(seconds):
            closed=self.home/'private-exited'
            if closed.exists():
                self.assertEqual(closed.read_text(),'live')
                (self.home/'resume-controls').write_text('live')
        with ExitStack() as stack:
            use=stack.enter_context
            use(patch.dict(os.environ,SteamAppId='888',WAND_BRIDGE_INNER='888',DISPLAY=':1'))
            use(patch.object(sys,'argv',['bridge','888',str(tool),'waitforexitandrun','game.exe']))
            use(patch.multiple(bridge,base=self.home,seed=self.home,fcntl=MagicMock(),environment=lambda t:self.home,wand_app=lambda p:tool))
            use(patch.object(bridge.time,'sleep',side_effect=tick))
            use(patch.object(bridge.rt,'game_pids',return_value=[]))
            use(patch.multiple(bridge.rt,STATE=self.home/'session',publish=MagicMock(side_effect=['live','next']),stop_client=MagicMock(),wait_game=MagicMock(return_value=0)))
            run=use(patch.object(bridge.subprocess,'Popen',side_effect=[game,private,control]))
            self.assertEqual(bridge.main(),0)
            calls=[c.args[0] for c in run.call_args_list]
            self.assertEqual(len(calls),3)
            self.assertEqual([c for c in calls if 'game.exe' in c],[calls[0]])
            self.assertFalse(any('debugging' in a for a in calls[1]))
            self.assertIn('--remote-debugging-address=127.0.0.1',calls[2])
            game.terminate.assert_not_called()
            game.kill.assert_not_called()
            self.assertFalse(flag.exists())
            self.assertFalse((self.home/'private-exited').exists())


    def test_desktop_uses_main_profile_without_debugging(self):
        import signin, runtime
        from unittest.mock import MagicMock
        from contextlib import ExitStack
        tool=self.root/'compatibilitytools.d/GE-Proton10-25/proton'
        tool.parent.mkdir(parents=True)
        tool.touch()
        client=MagicMock()
        client.wait.return_value=0
        with ExitStack() as stack:
            use=stack.enter_context
            use(patch.dict(sys.modules,fcntl=MagicMock()))
            use(patch.object(sys,'path',list(sys.path)))
            use(patch.object(sys,'argv',['signin.py','--desktop']))
            use(patch.dict(os.environ,DISPLAY=':0',XDG_CURRENT_DESKTOP='KDE'))
            use(patch.object(os,'geteuid',return_value=1000,create=True))
            use(patch.object(os,'getuid',return_value=self.home.stat().st_uid,create=True))
            use(patch.object(os,'umask'))
            use(patch.object(signin,'mark'))
            use(patch.object(runtime,'rotate_legacy'))
            use(patch.multiple(library,BASE=self.home,STEAM=self.root,wand_app=lambda p:self.home/'Wand.exe'))
            run=use(patch.object(signin.subprocess,'Popen',return_value=client))
            self.assertEqual(signin.main(),0)
            cmd=run.call_args.args[0]
            self.assertFalse(any('debugging' in x for x in cmd))
            self.assertEqual(run.call_args.kwargs['env']['STEAM_COMPAT_DATA_PATH'],str(self.home/'ge'))
            self.assertEqual(cmd[-2],str(self.home/'Wand.exe'))

    def test_popup_blocks_client_access_until_current_confirmation(self):
        from unittest.mock import MagicMock
        http=MagicMock()
        state=dict(app='123',session='live',window=False,signin=True)
        flag=self.home/'signin-next'
        show=self.home/'show-client'
        flag.touch()
        show.touch()
        with patch.object(panel,'BASE',self.home),patch.object(panel,'session',return_value=state),patch.dict(sys.modules,aiohttp=http):
            def request(op,session='live'):
                return asyncio.run(panel.invoke(dict(op=op,session=session)))
            for op in ('status','start','stop','select','change','resume'):
                self.assertEqual(request(op)['phase'],'signin')
            self.assertEqual(request('continue','old')['phase'],'waiting')
            self.assertTrue(flag.exists() and show.exists())
            self.assertEqual(request('continue')['phase'],'waiting')
            self.assertFalse(flag.exists() or show.exists())
            http.ClientSession.assert_not_called()

    def test_private_mode_cancels_popup(self):
        plugin=main.Plugin()
        plugin._error=''
        async def configure():
            plugin._panel_lock=asyncio.Lock()
            await plugin.set_window(True)
            await plugin.prepare_signin()
            self.assertTrue((self.home/'signin-next').exists())
            self.assertFalse((self.home/'window-mode').exists())
            await plugin.set_window(True)
            self.assertFalse((self.home/'signin-next').exists())
            self.assertTrue((self.home/'window-mode').exists())
        with patch.object(main,'BASE',self.home),patch.object(os,'geteuid',return_value=1000,create=True):
            asyncio.run(configure())

    def test_popup_one_game_one_wand(self):
        from unittest.mock import MagicMock
        from contextlib import ExitStack
        tool=self.home/'proton'
        tool.touch(mode=0o755)
        (tool.parent/'version').touch()
        (self.home/'signin-next').touch()
        game,client=MagicMock(),MagicMock()
        game.poll.return_value=None
        client.poll.return_value=0
        def playing(proc,prefix,display,marker):
            self.assertIs(proc,game)
            self.assertTrue((self.home/'show-client').exists())
            state=dict(app='321',session='fresh',window=False,signin=True)
            with patch.object(panel,'session',return_value=state),patch.object(panel,'BASE',self.home):
                for op in ['status','continue']:
                    asyncio.run(panel.invoke(dict(op=op,session='fresh')))
            self.assertFalse((self.home/'show-client').exists())
            game.kill.assert_not_called()
            game.terminate.assert_not_called()
            client.terminate.assert_not_called()
            client.kill.assert_not_called()
            return 0
        with ExitStack() as stack:
            use=stack.enter_context
            use(patch.dict(os.environ,SteamAppId='321',WAND_BRIDGE_INNER='321',DISPLAY=':1'))
            use(patch.object(sys,'argv',['bridge','321',str(tool),'waitforexitandrun','game.exe']))
            use(patch.multiple(bridge,base=self.home,seed=self.home,fcntl=MagicMock(),environment=lambda t:self.home,wand_app=lambda p:tool))
            use(patch.object(bridge.time,'sleep'))
            publish=MagicMock(return_value='fresh')
            use(patch.multiple(bridge.rt,STATE=self.home/'session',publish=publish,stop_client=MagicMock(),wait_game=playing))
            run=use(patch.object(bridge.subprocess,'Popen',side_effect=[game,client]))
            self.assertEqual(bridge.main(),0)
            publish.assert_called_once_with(self.home/'ge','321',False,True)
            self.assertEqual(run.call_count,2)
            self.assertIn('game.exe',run.call_args_list[0].args[0])
            self.assertIn('--remote-debugging-address=127.0.0.1',run.call_args_list[1].args[0])


    def test_busy_legacy_service_retries_lock(self):
        from unittest.mock import MagicMock
        api=MagicMock()
        api.flock.side_effect=[BlockingIOError(),None]
        with patch.object(bridge,'fcntl',api),patch.object(bridge,'report'),patch.object(bridge.time,'sleep'),patch.object(bridge.guard,'legacy',return_value=True),patch.object(bridge.guard,'release',return_value=True) as release:
            self.assertTrue(bridge.acquire(object(),False))
            release.assert_called_once()
            self.assertEqual(api.flock.call_count,2)

    def test_busy_live_game_never_stopped(self):
        from unittest.mock import MagicMock
        api=MagicMock()
        api.flock.side_effect=BlockingIOError()
        with patch.object(bridge,'fcntl',api),patch.object(bridge,'report'),patch.object(bridge.time,'sleep'),patch.object(bridge.guard,'legacy',return_value=False),patch.object(bridge.guard,'release') as release:
            self.assertFalse(bridge.acquire(object(),False))
            release.assert_not_called()

    def test_normal_lock_avoids_service_manager(self):
        from unittest.mock import MagicMock
        with patch.object(bridge,'fcntl',MagicMock()),patch.object(bridge.guard,'legacy') as check:
            self.assertTrue(bridge.acquire(object(),False))
            check.assert_not_called()

    def test_release_rechecks_lock_and_uses_fixed_unit(self):
        import guard
        with patch.object(guard,'legacy',return_value=False) as legacy,patch.object(guard,'service') as service,patch.object(guard,'locked',return_value=False):
            self.assertFalse(guard.release(self.home,self.home))
            service.assert_not_called()
            legacy.return_value=True
            self.assertTrue(guard.release(self.home,self.home))
            service.assert_called_once_with('stop','--no-block','wand-bridge-signin.service')

    def test_matching_script_but_other_service_is_rejected(self):
        import guard
        from unittest.mock import MagicMock
        path=MagicMock()
        path.__truediv__.return_value=path
        path.stat.return_value.st_uid=1000
        path.read_bytes.return_value=b'python3'+bytes(1)+bytes(self.home/'signin.py')+bytes(1)
        with patch.object(guard,'holder',return_value='456'),patch.object(guard,'Path',return_value=path),patch.object(guard.os,'getuid',return_value=1000,create=True),patch.object(guard,'service',return_value='999') as query:
            self.assertFalse(guard.legacy(self.home,self.home))
            query.return_value='456'
            self.assertTrue(guard.legacy(self.home,self.home))
            path.read_bytes.return_value=b'other'
            self.assertFalse(guard.legacy(self.home,self.home))


    def test_first_window_focus_once_and_manual_retry(self):
        from unittest.mock import MagicMock
        child=MagicMock()
        child.poll.side_effect=[None,None,None,None,0]
        flag=self.home/'show-client'
        flag.touch()
        seq=iter(range(4))
        def tick(timeout):
            if next(seq)==2:
                os.utime(flag,(1000000000,1000000000))
            raise bridge.subprocess.TimeoutExpired('mock',timeout)
        child.wait.side_effect=tick
        actions=[]
        def x(cmd,**kw):
            actions.append(cmd[1:])
            value={'search':'101\n102','getwindowpid':'42' if cmd[-1]=='101' else '43'}.get(cmd[1],'')
            return types.SimpleNamespace(returncode=0,stdout=value)
        def procfile(p):
            if p.name=='environ':
                return b'WINEPREFIX='+bytes(self.home)+(b'/pfx' if p.parent.name=='42' else b'/other/pfx/')
            return b'C:\\Wand.exe'
        with patch.object(bridge,'base',self.home),patch.object(bridge.subprocess,'Popen',return_value=child),patch.object(bridge.subprocess,'run',side_effect=x),patch.object(bridge.time,'monotonic',side_effect=[0,10,11,12,13]),patch.object(Path,'is_file',return_value=True),patch.object(Path,'read_text',lambda p:'CrBrowserMain'),patch.object(Path,'read_bytes',procfile):
            bridge.run_shared(['mock'],self.home)
        self.assertEqual(actions.count(['windowactivate','101']),2)
        self.assertEqual(actions.count(['windowraise','101']),2)
        self.assertNotIn(['windowactivate','102'],actions)
        self.assertNotIn(['windowunmap','101'],actions)


    def test_only_actual_linux_command_for_this_game(self):
        self.add(925,'One')
        binary=self.apps/'common/Folder/somegame'
        binary.write_bytes(b'\x7fELF\x02\x01'+bytes(10)+b'\x03\x00\x3e\x00')
        with patch.object(os,'access',return_value=True):
            self.assertTrue(library.native_launch('925',[str(binary)],self.root))
            self.assertTrue(library.native_launch('925',['_v2-entry-point','--verb=waitforexitandrun','--',str(binary)],self.root))
            self.assertFalse(library.native_launch('926',[str(binary)],self.root))
            for cmd in [['proton','run',str(binary)],[str(binary),'app.exe'],['unknown',str(binary)],['run','--']]:
                self.assertFalse(library.native_launch('925',cmd,self.root))
            binary.write_bytes(b'#!/bin/sh\nexit 0\n')
            self.assertFalse(library.native_launch('925',[str(binary)],self.root))

    def test_nested_steam_launch(self):
        self.add(925,'One')
        binary=self.apps/'common/Folder/a game'
        binary.write_bytes(b'\x7fELF\x02\x01'+bytes(10)+b'\x03\x00\x3e\x00')
        args=['steam-launch-wrapper','-x','abc','--','reaper','a','b','--','_v2-entry-point','--verb=waitforexitandrun','--',str(binary)]
        with patch.object(os,'access',return_value=True):
            self.assertTrue(library.native_launch('925',args,self.root))
            for cmd in [args[:-1],args[:-2],args[:-1]+['proton','run',str(binary)],args[:-1]+['unknown','--',str(binary)]]:
                self.assertFalse(library.native_launch('925',cmd,self.root))
            import time
            status='12:22  925 - Unrecognized launch command. Launching normally.'
            log=self.root/'logs/gameprocess_log.txt'
            log.parent.mkdir()
            line=f"[12:22:32] '{self.home / 'launch.py'} 925 "+shlex.join(args[:-1])+f' "{binary}"\''
            log.write_text(line)
            check=lambda:library.previous_native(status,time.time(),self.root,self.home)
            self.assertTrue(check())
            self.assertFalse(library.previous_native(status,time.time()-4000,self.root,self.home))
            for bad in [line.replace('12:22','12:23'),line.replace('925','926'),line.replace('reaper','unknown')]:
                log.write_text(bad)
                self.assertFalse(check())

    def test_only_native_status_reaches_matching_game(self):
        plugin=main.Plugin()
        plugin._error=''
        (self.home/'plugin-path').touch()
        log=self.home/'bridge-status.txt'
        with patch.object(main,'BASE',self.home),patch.object(main,'STEAM',self.root),patch.object(main,'games',return_value=[('92',{},self.home),('925',{},self.home)]):
            for reason,expected in [('Native Linux executable detected.',925),('No compatible Proton command.',None),('Unrecognized launch command.',None),('Steam ID mismatch.',None)]:
                log.write_text('12:35  925 - '+reason+' Launching normally.')
                self.assertEqual(plugin._scan()['native'],expected)
            log.write_text('12:35  Open Wand Bridge in Decky to start your trainer.')
            self.assertIsNone(plugin._scan()['native'])

    def test_native_passes_through_unchanged(self):
        self.add(925,'One')
        binary=self.apps/'common/Folder/somegame'
        binary.write_bytes(b'\x7fELF\x02\x01'+bytes(10)+b'\x03\x00\x3e\x00')
        with patch.object(bridge,'STEAM',self.root),patch.object(sys,'argv',['bridge','925',str(binary)]),patch.dict(os.environ,SteamAppId='925'),patch.object(os,'access',return_value=True),patch.object(bridge,'report') as report,patch.object(os,'execvp',side_effect=SystemExit) as run:
            with self.assertRaises(SystemExit):bridge.main()
            report.assert_called_once_with('925 - Native Linux executable detected. Launching normally.')
            run.assert_called_once_with(str(binary),[str(binary)])

    def run_case(self,native,version='Proton 10.0',runtime='SteamLinuxRuntime_sniper'):
        from unittest.mock import MagicMock
        self.add(925,'Example')
        game=self.apps/'common/Folder/example'
        game.write_bytes(b'\x7fELF\x02\x01'+bytes(10)+b'\x03\x00\x3e\x00')
        tool=self.apps/'common'/version/'proton'
        tool.parent.mkdir(parents=True)
        tool.touch()
        (tool.parent/'version').touch()
        wrappers=['steam-launch-wrapper','-x','abc','--','reaper','a','b','--',str(self.apps/'common'/runtime/'_v2-entry-point'),'--verb=waitforexitandrun','--']
        tail=[str(game)] if native else [str(tool),'waitforexitandrun',str(game)+'.exe']
        ge=self.root/'compatibilitytools.d/GE-Proton10-25/proton'
        ge.parent.mkdir(parents=True)
        ge.touch()
        (ge.parent/'version').touch()
        argv=['bridge','925',*wrappers,*tail]
        with patch.dict(os.environ,{'SteamAppId':'925','DISPLAY':':1'}),patch.object(sys,'argv',argv),patch.object(bridge,'STEAM',self.root),patch.object(bridge,'base',self.home),patch.object(bridge,'environment',return_value=self.home),patch.object(bridge,'wand_app',return_value=tool),patch.object(bridge.shutil,'which',return_value=None),patch.object(bridge,'fcntl',MagicMock()),patch.object(os,'access',return_value=True),patch.object(bridge,'run_shared',return_value=0) as dispatch,patch.object(bridge,'report') as report,patch.object(os,'execvp',side_effect=SystemExit) as normal:
         if native:
          with self.assertRaises(SystemExit):bridge.main()
          normal.assert_called_once_with(wrappers[0],wrappers+tail)
          report.assert_called_once_with('925 - Native Linux executable detected. Launching normally.')
          dispatch.assert_not_called()
         else:
          self.assertEqual(bridge.main(),0)
          command=dispatch.call_args.args[0]
          self.assertEqual(command[:len(wrappers)],wrappers)
          self.assertEqual(command[-3:],tail)
          normal.assert_not_called()
    def test_sniper_native(self):self.run_case(True)
    def test_sniper_proton(self):self.run_case(False)
    def test_proton11_respects_steam(self):self.run_case(False,'Proton 11.0','SteamLinuxRuntime_4')
    def test_clean_scan(self):
        plugin=main.Plugin()
        plugin._error=''
        with patch.object(main,'BASE',self.home),patch.object(main,'STEAM',self.root),patch.object(main,'games',return_value=[]):
            r=plugin._scan()
            self.assertFalse(r['ready'])
            self.assertIn('Install Wand',r['status'])

if __name__=='__main__':unittest.main()
