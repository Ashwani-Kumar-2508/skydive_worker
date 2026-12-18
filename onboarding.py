"""First run in the logged-in user's GUI. Only the CLI stores Feishu credentials."""
import json
import re
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

import sky
import transport as fs


def profile():
    result = subprocess.run([fs.CLI, 'profile', 'list'], stdin=subprocess.DEVNULL,
                            capture_output=True, text=True, check=True, timeout=15)
    items = json.loads(result.stdout)
    if items == []:
        return ''
    for item in items:
        if item.get('effective', item.get('active')) and re.fullmatch('cli_[A-Za-z0-9]+', item.get('appId','')):
            return item['appId']
    raise ValueError('No active profile')


def link(line, registering):
    try:
        if registering:
            url = line.strip()
            if not url.startswith('https://open.feishu.cn/page/cli?'):
                return
        else:
            value = json.loads(line)
            if not isinstance(value, dict) or value.get('event') != 'device_authorization':
                return
            url = value['verification_uri_complete']
        if not isinstance(url, str) or not re.fullmatch(r'https://[^\s\\]{1,2048}', url):
            return
        parts = urlsplit(url)
        if parts.netloc in ('open.feishu.cn','accounts.feishu.cn','accounts.larksuite.com',
                            'open.larksuite.com','passport.feishu.cn') and parts.query:
            return url
    except (KeyError, ValueError):
        return


class Setup:
    def __init__(self):
        self.view = dict(phase='checking')
        self.worker = None
        self.retry = 0
        self.app = ''
        self.process = None
        self.stopping = False

    def cancel(self):
        proc = self.process
        if proc and proc.poll() is None:
            proc.kill()

    def device(self, registering):
        phase = 'create' if registering else 'login'
        self.view = dict(phase='checking')
        args = (['config','init','--new','--brand','feishu'] if registering else
                ['auth','login','--scope','auth:user.id:read','--json'])
        with subprocess.Popen([fs.CLI]+args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True) as proc:
            self.process = proc
            if self.stopping:
                self.cancel()
            timer = threading.Timer(600, proc.kill)
            timer.daemon = True
            timer.start()
            try:
                for line in proc.stdout:
                    url = link(line, registering)
                    if url:
                        self.view = dict(phase=phase, verification=url)
                if proc.wait():
                    self.view = dict(phase='expired')
                    return False
                return True
            finally:
                self.process = None
                timer.cancel()
                if proc.poll() is None:
                    proc.kill()
                if 'verification' in self.view:
                    self.view = dict(phase='checking')

    def connect(self, action, data):
        try:
            current = profile()
            if action == 'check' or current != self.app:
                self.app = current
                self.view = dict(phase='existing' if current else 'choice', app=current)
                return
            if not current:
                if action == 'new':
                    if not self.device(True):
                        return
                elif action == 'import':
                    aid = data.get('app','').strip()
                    secret = data.pop('secret','').strip()
                    if not re.fullmatch('cli_[a-zA-Z0-9]+', aid) or not re.fullmatch(r'[^\s]{1,512}', secret):
                        self.view = dict(phase='invalid')
                        return
                    result = subprocess.run([fs.CLI, 'config','init','--app-id',aid,
                                             '--app-secret-stdin','--brand','feishu'],
                                            input=secret+'\n', text=True, capture_output=True, timeout=45)
                    del secret
                    if result.returncode:
                        self.view = dict(phase='invalid')
                        return
                else:
                    self.view = dict(phase='choice')
                    return
                self.app = profile()
                if not self.app:
                    raise ValueError()
            auth = fs.invoke(['auth','status','--json'])
            if auth.get('appId') != self.app:
                raise ValueError()
            user = (auth.get('identities') or {}).get('user') or {}
            if not user.get('openId') or action == 'login':
                if action == 'retry':
                    self.view = dict(phase='existing',app=self.app)
                    return
                if not self.device(False):
                    return
            try:
                fs.bind(expected=self.app)
            except fs.OwnerMismatch:
                self.view = dict(phase='owner', app=self.app)
                return
            except (RuntimeError, ValueError, KeyError, subprocess.TimeoutExpired) as err:
                # Never forward CLI output, diagnostics or authorization links to disk.
                self.retry = time.monotonic()+30
                self.view = dict(phase='permissions',app=self.app,
                                 scopes=Path('feishu-scopes.json').read_text(),
                                 reason=str(err) if type(err) is RuntimeError else '')
                return
            self.view = dict(phase='ready')
        except Exception as err:
            fs.log('setup_error '+type(err).__name__)
            self.view = dict(phase='error')

    def handle(self, data):
        op = data.get('op')
        urls = dict(access='x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility',
                    chat='/Applications/ChatGPT.app', console='https://open.feishu.cn/app/'+self.app,
                    authorize=self.view.get('verification'))
        if op == 'cancel':
            self.cancel()
        elif op in urls and urls[op]:
            try:
                subprocess.run(['/usr/bin/open',urls[op]],capture_output=True,timeout=10)
            except (OSError, subprocess.TimeoutExpired):
                fs.log('setup_open_failed')
        elif not self.worker or not self.worker.is_alive():
            if op == 'poll' and self.view['phase'] == 'permissions' and time.monotonic() >= self.retry:
                op = 'retry'
            if op in ('check','new','import','connect','login','retry'):
                if op != 'retry':
                    self.view = dict(phase='checking')
                self.worker = threading.Thread(target=self.connect,args=(op,data),daemon=True)
                self.worker.start()
        return self.view


def run():
    fs.CLI = Path('setup-cli').read_text().strip()
    setup = Setup()
    setup.handle(dict(op='check'))
    last = 0
    state = 'checking'
    with subprocess.Popen([str(Path('数字员工工作台').resolve()), '--setup'], text=True,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as gui:
        try:
            for line in gui.stdout:
                request = json.loads(line)
                del line
                view = setup.handle(request)
                if time.monotonic()-last > 2:
                    try:
                        state = sky.readiness(sky.ax())
                    except sky.Blocked as err:
                        state = str(err)
                    last = time.monotonic()
                if view['phase'] == 'ready':
                    return
                if Path('show-setup').exists():
                    Path('show-setup').unlink()
                    print('{"show":true}', file=gui.stdin)
                print(json.dumps(dict(id=request['id'],value=dict(view,sky=state))),
                      file=gui.stdin, flush=True)
                if request.get('op') == 'poll':
                    tmp = Path('status.tmp')
                    tmp.write_text(json.dumps(dict(updated=int(time.time()), window=True,
                                      feishu='unbound',setup=view['phase'],skydive=state)))
                    tmp.replace('status.json')
        finally:
            setup.stopping = True
            setup.cancel()
            gui.stdin.close()
    raise RuntimeError('Setup window closed')
