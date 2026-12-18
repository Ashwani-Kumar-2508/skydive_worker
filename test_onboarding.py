"""Exercise first-run paths without a real Feishu identity or Mac permissions."""
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import onboarding as ob
from scripts.verify import issues


APP = 'cli_demo'
AUTH = dict(appId=APP, identities={'user':{'openId':'ou_owner'}})


class TestSetup(unittest.TestCase):
    def test_only_device_urls(self):
        qr = 'https://open.feishu.cn/page/cli?user_code=TEST&from=cli'
        self.assertEqual(ob.link('  '+qr+'\n', True), qr)
        def message(url):
            return json.dumps(dict(event='device_authorization',verification_uri_complete=url))
        self.assertEqual(ob.link(message(qr), False), qr)
        for url in ['http://open.feishu.cn/page/cli?a',qr.replace('.cn','.cn.example.com'),
                    'https://example.org@accounts.feishu.cn/?code=x','file:///tmp/a','garbage']:
            self.assertIsNone(ob.link(url, True))
            self.assertIsNone(ob.link(message(url), False))
        self.assertIsNone(ob.link(qr, False))
        self.assertIsNone(ob.link('{"device_code":"test"}', False))

    @patch('onboarding.subprocess.run')
    def test_profiles(self, run):
        run.return_value.stdout = '[]'
        self.assertEqual(ob.profile(), '')
        run.return_value.stdout = json.dumps([dict(effective=True,appId=APP)])
        self.assertEqual(ob.profile(), APP)
        for invalid in ('{}','bad','[{}]'):
            run.return_value.stdout = invalid
            with self.assertRaises(ValueError):
                ob.profile()

    @patch('onboarding.fs.bind')
    @patch('onboarding.fs.invoke', return_value=dict(appId=APP))
    @patch('onboarding.profile', side_effect=['','',APP])
    def test_scan_new_then_login(self, profile, invoke, bind):
        flow = ob.Setup()
        flow.connect('check', {})
        self.assertEqual(flow.view['phase'],'choice')
        with patch.object(flow, 'device', return_value=True) as device:
            flow.connect('new', {})
        self.assertEqual([c.args[0] for c in device.call_args_list], [True,False])
        bind.assert_called_once_with(expected=APP)
        self.assertEqual(flow.view,dict(phase='ready'))

    @patch('onboarding.fs.bind')
    @patch('onboarding.fs.invoke', return_value=AUTH)
    @patch('onboarding.profile', return_value=APP)
    def test_protect_existing_and_recheck(self, profile, invoke, bind):
        flow = ob.Setup()
        with patch.object(flow,'device') as device:
            flow.connect('new', {})
            self.assertEqual(flow.view, dict(phase='existing',app=APP))
            bind.assert_not_called()
            bind.side_effect = [ob.fs.OwnerMismatch(), RuntimeError('missing scopes'), None]
            flow.connect('connect', {})
            self.assertEqual(flow.view['phase'],'owner')
            flow.connect('connect', {})
            self.assertEqual(flow.view['phase'],'permissions')
            self.assertIn('im:message:send_as_bot',flow.view['scopes'])
            flow.connect('retry', {})
            self.assertEqual(flow.view['phase'],'ready')
            device.assert_not_called()

    @patch('onboarding.fs.bind')
    @patch('onboarding.fs.invoke', return_value=AUTH)
    @patch('onboarding.profile', side_effect=['',APP])
    @patch('onboarding.subprocess.run')
    def test_import_secret_stdin_only(self, run, profile, invoke, bind):
        flow = ob.Setup()
        data = dict(app=APP,secret='test-only')
        run.return_value = subprocess.CompletedProcess([],0)
        flow.connect('import',data)
        self.assertEqual(run.call_args.kwargs['input'],'test-only\n')
        self.assertNotIn('test-only',str((run.call_args.args,flow.view,data)))
        bind.assert_called_once_with(expected=APP)

    @patch('onboarding.subprocess.Popen')
    def test_expired_clears_url(self, popen):
        flow = ob.Setup()
        proc = popen.return_value.__enter__.return_value
        proc.stdout = io.StringIO('https://open.feishu.cn/page/cli?user_code=test\n')
        proc.wait.return_value = 1
        self.assertFalse(flow.device(True))
        self.assertEqual(flow.view,dict(phase='expired'))
        self.assertIsNone(flow.process)
        self.assertIn('绑定',issues(dict(updated=1,window=True,setup='choice'),1)[0])

    @patch('transport.check_events')
    @patch('transport.invoke',return_value=AUTH)
    @patch('transport.get')
    def test_bind_owner_required_and_atomic(self,get,invoke,check):
        with tempfile.TemporaryDirectory() as tmp, patch.object(ob.fs,'CONFIG',Path(tmp)/'config.json'):
            app = dict(owner=dict(owner_id='ou_other'), scopes=[])
            get.return_value = dict(app=app)
            with self.assertRaises(ob.fs.OwnerMismatch):
                ob.fs.bind(expected=APP)
            app['owner']['owner_id']='ou_owner'
            app['scopes']=[dict(scope='im:message:send_as_bot')]
            with patch('sys.stderr',io.StringIO()), self.assertRaisesRegex(RuntimeError,'p2p'):
                ob.fs.bind(expected=APP)
            self.assertFalse(ob.fs.CONFIG.exists())
            keys = json.loads(Path(ob.__file__).with_name('feishu-scopes.json').read_text())['scopes']['tenant']
            app['scopes']=[dict(scope=s) for s in keys]
            get.side_effect=[dict(app=app),dict(open_id='ou_bot', app_name='test')]
            with patch('sys.stdout',io.StringIO()) as out:
                ob.fs.bind(expected=APP)
                self.assertEqual(out.getvalue(),'')
            self.assertEqual(json.loads(ob.fs.CONFIG.read_text())['owner'],'ou_owner')
            self.assertEqual(ob.fs.CONFIG.stat().st_mode & 0o777,0o600)


class TestBootstrap(unittest.TestCase):
    def test_prompt_parity(self):
        base = Path(__file__).parent
        commands = set()
        for name in ('README.md', 'README.zh-CN.md', 'INSTALL.md', 'INSTALL.en.md'):
            doc = (base/name).read_text()
            cmd, = [line for line in doc.splitlines() if line.startswith('d=$(mktemp -d)')]
            self.assertIn('/octer-ai/skydive_worker/main/setup.sh', cmd)
            commands.add(cmd)
        self.assertEqual(len(commands), 1)

    def test_reopen_without_network_or_restart(self):
        import os
        import shutil
        if not Path('/usr/bin/python3').is_file():
            self.skipTest('System Python is required by the bootstrap')
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            base = home/'Library/Application Support/FeishuSkydive'
            base.mkdir(parents=True)
            (base/'数字员工工作台').touch(mode=0o700)
            (base/'setup-cli').touch()
            (base/'status.json').write_text(json.dumps(dict(
                window=True,setup='choice',updated=int(ob.time.time()),skydive='accessibility')))
            script = home/'setup.sh'
            shutil.copyfile(Path(__file__).with_name('setup.sh'),script)
            for command, code in {'uname':'echo Darwin','sw_vers':'echo 27.1','id':'echo 502',
                                  'xcode-select':'exit 0','xcrun':'exit 0',
                                  'git':'exit 99','curl':'exit 99','launchctl':'exit 99',
                                  'sleep':'rm -f "$HOME/Library/Application Support/FeishuSkydive/show-setup"'}.items():
                stub = home/command
                stub.write_text('#!/bin/bash\n'+code+'\n')
                stub.chmod(0o700)
            result = subprocess.run(['/bin/bash',str(script)],text=True,capture_output=True,timeout=10,
                                    env=dict(os.environ, HOME=tmp, PATH=tmp+':/bin:/usr/bin'))
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn('INSTALLED_WAITING_FOR_FEISHU choice',result.stdout)
            self.assertFalse((home/'Developer').exists())
