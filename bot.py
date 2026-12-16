"""Keep Feishu reception independent from Skydive and the local work window."""
import fcntl
import json
import os
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import sky
import transport as fs
from workbench import Desk, Feedback

ERRORS = {
    'rules': '请检查工作指令是否为空或超出总额度。',
    'rules_limit': '工作指令连同分隔标题不能超过 3000 字节。',
    'memory_limit': '知识库不能超过 3000 字节。',
    'evolution_limit': '请将自进化记忆精简到 4000 字节以内。',
    'owner_sync': '请先由本人核对工作指令和知识库，点击「保存并同步」。',
    'heading': '请移除正文中与系统分隔标题相同的文字。',
    'rule_secret': '检测到疑似凭据，请移除并改用 Mac 的「密码」App。',
    'conflict': 'Skydive 已有其他指令，已保留。请先在原生设置中合并并核对，再保存相同内容。',
    'editing': '请先保存或关闭 Skydive 正在编辑的指令。',
    'accessibility': '请在 macOS 辅助功能中允许 FeishuSkydive。',
    'closed': '请先打开 ChatGPT。',
    'activate': '无法将 ChatGPT 切到前台。请先打开 ChatGPT 主窗口，再重试保存。',
    'settings_page': '未找到 Skydive 设置入口。请先在 ChatGPT 设置中打开 Skydive，再重试。',
    'skydive_page': 'Skydive 设置页未加载完成，请稍后重试。',
    'editor': '未能打开 Skydive 自定义指令编辑框，工作台草稿已保留。',
    'button': '未能操作 Skydive 设置页面的按钮。请核对原生指令后重试。',
    'write': 'Skydive 编辑框中的内容与草稿不一致，已停止保存。请检查原生编辑框。',
    'verify': '已点击保存，但回读的指令与草稿不一致。请核对 Skydive 自定义指令。',
    'sync_timeout': '同步 Skydive 设置超时，草稿已保留。请核对原生指令后重试。',
}


def background(fn, *args):
    threading.Thread(target=fn,args=args,daemon=True).start()


class Window:
    def __init__(self, desk):
        self.desk = desk
        self.lock = threading.Lock()
        self.ready = threading.Event()
        self.proc = None

    def post(self, proc, packet):
        with self.lock:
            if proc != self.proc or not proc or proc.poll() is not None:
                return
            proc.stdin.write(json.dumps(packet,ensure_ascii=False)+'\n')
            proc.stdin.flush()

    def respond(self, proc, req):
        response = {'id': req['id']}
        try:
            response['value'] = self.desk.action(req)
            if req['op']=='state':
                self.ready.set()
        except sky.Blocked as exc:
            code = str(exc) if str(exc) in ERRORS else 'settings'
            fs.log('sync_error ' + code)
            response['error'] = ERRORS.get(str(exc), '未确认原生设置已保存，请检查 ChatGPT 设置中的 Skydive 页面。')
        except Feedback as exc:
            response['error'] = str(exc)
        except Exception as exc:
            fs.log('desk_error '+type(exc).__name__)
            response['error'] = '操作未完成，请检查连接与文件权限。'
        if req['op'] in ('save','save_evolution'):
            self.post(proc, {'show':True})
        self.post(proc, response)

    def supervise(self):
        with ThreadPoolExecutor(max_workers=5) as pool:
            while os.getppid()>1:
                self.ready.clear()
                try:
                    self.proc = subprocess.Popen([os.path.abspath('数字员工工作台')],
                        stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
                    for line in self.proc.stdout:
                        pool.submit(self.respond,self.proc,json.loads(line))
                except Exception as exc:
                    fs.log('window_error '+type(exc).__name__)
                self.ready.clear()
                time.sleep(3)


def remind(desk, window):
    """Only serialize access to the composer. Never wait for a task result."""
    with desk.db() as db:
        m = db.execute("""SELECT mid,chat,kind,resource FROM messages WHERE notice='pending' AND NOT handled
                          ORDER BY stamp,rowid LIMIT 1""").fetchone()
    if not m or not window.ready.is_set():
        return False
    # A live post event can be flattened to text. Fetch its manifest before
    # alerting Skydive. If Feishu is slow or unavailable, allow an in-app retry.
    if m['kind'] == 'post' and not m['resource']:
        try:
            desk.load_post(m['chat'], m['mid'])
        except Exception as exc:
            fs.log('post_resources_error ' + type(exc).__name__)
    with desk.control:
        with desk.db() as db:
            if not sky.synced(desk.evolution(db)['body']):
                fs.status['skydive'] = 'rules'
                return False
        sky.prepare()
        with desk.db() as db:
            if not db.execute("""UPDATE messages SET notice='sending'
                                  WHERE mid=? AND NOT handled AND notice='pending'""", (m['mid'],)).rowcount:
                return False
        result = 'uncertain'
        try:
            window.post(window.proc, {'show':True})
            sky.notify()
            result = 'sent'
        except sky.Blocked as exc:
            if str(exc) in ('draft','closed','window','focus','accessibility'):
                result = 'pending'
            raise
        finally:
            with desk.db() as db:
                db.execute("UPDATE messages SET notice=? WHERE mid=?", (result,m['mid']))
    return True


def main():
    os.umask(0o077)
    lock = open('service.lock','w')
    fcntl.flock(lock,fcntl.LOCK_EX)
    Path('pid').write_text(str(os.getppid()))
    cfg = json.loads(fs.CONFIG.read_text())
    fs.CLI = cfg['cli']
    desk = Desk(cfg)
    window = Window(desk)
    workers = ThreadPoolExecutor(max_workers=2)

    def identify(mid, migrate=False):
        try:
            desk.identify(mid, migrate)
        except Exception as exc:
            fs.log('identity_error '+type(exc).__name__)

    def receive(event):
        if desk.receive(event):
            workers.submit(identify,event['message_id'])

    with desk.db() as db:
        if not db.execute('SELECT 1 FROM rooms').fetchone():
            previous = db.execute('SELECT mid FROM seen ORDER BY ts DESC LIMIT 1').fetchone()
            if previous:
                workers.submit(identify, previous['mid'], True)
    background(window.supervise)
    background(fs.watch,cfg,receive)
    fs.log('service_start')
    while os.getppid()>1:
        desk.wake.clear()
        again = False
        try:
            tree = sky.ax()
            fs.status['skydive'] = sky.readiness(tree)
            if sky.composer(tree) != 'draft':
                again = remind(desk, window)
        except sky.Blocked as exc:
            fs.status['skydive'] = str(exc)
        except Exception as exc:
            fs.log('reminder_error '+type(exc).__name__)
            fs.status['skydive'] = 'error'
        with desk.db() as db:
            fs.status['pending'], fs.status['uncertain'] = db.execute(
                """SELECT COUNT(CASE WHEN notice='pending' THEN 1 END),
                          COUNT(CASE WHEN notice='uncertain' THEN 1 END) FROM messages WHERE NOT handled""").fetchone()
            fs.status['rules'] = sky.synced(desk.evolution(db)['body'])
        fs.status['window'] = window.ready.is_set()
        tmp = Path('status.tmp')
        tmp.write_text(json.dumps(dict(fs.status, updated=int(time.time()))))
        tmp.replace('status.json')
        if not again:
            desk.wake.wait(2)


if __name__ == '__main__':
    main()
