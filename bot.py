"""Keep Feishu reception independent from Skydive and the local work window."""
import fcntl
import json
import os
import sqlite3
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import schedules
import sky
import transport as fs
from workbench import Desk, Feedback

ERRORS = {
    'rules': '请检查工作指令是否为空或超出总额度。',
    'rules_limit': '工作指令不能超过 3000 字节。',
    'memory_limit': '知识库不能超过 2900 字节。',
    'evolution_limit': '请将自进化记忆精简到 4000 字节以内。',
    'owner_sync': '请先由本人核对工作指令和知识库，点击「保存并同步」。',
    'heading': '请移除正文中与系统分隔标题相同的文字。',
    'rule_secret': '检测到疑似凭据，请移除并改用 Mac 的「密码」App。',
    'conflict': '原生指令有变化。请先在工作指令中点「保存并同步」，再保存记忆。',
    'stale_rules': '工作台本地指令已有新版本。请先复制草稿，重新打开后核对。',
    'editing': '请先保存或关闭 Skydive 正在编辑的指令。',
    'accessibility': '请在 macOS 辅助功能中允许 FeishuSkydive。',
    'closed': '请先打开 ChatGPT。',
    'activate': '无法将 ChatGPT 切到前台。请先打开 ChatGPT 主窗口，再重试保存。',
    'settings_page': '未找到 Skydive 设置入口。请先在 ChatGPT 设置中打开 Skydive，再重试。',
    'skydive_page': '未能切换到 Skydive。请在 ChatGPT 设置中选择 Skydive，再点保存并同步。',
    'editor': '未能打开 Skydive 自定义指令编辑框，工作台草稿已保留。',
    'button': '未确认保存窗口已关闭。请核对 Skydive 编辑框中的内容，保存后再回工作台同步。',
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


def initialize_rules(desk):
    with desk.control:
        fs.status['initializing'] = True
        try:
            with desk.db() as db:
                body = desk.evolution(db)['body']
            if sky.initialize_rules(body) is False:
                fs.status['initial_notice'] = 'return'
        except sky.Blocked as exc:
            fs.status['initial_notice'] = 'conflict' if str(exc) in ('conflict','editing') else 'failed'
            fs.log('initial_sync_error '+str(exc))
        except (OSError, ValueError, sqlite3.Error) as exc:
            fs.status['initial_notice'] = 'failed'
            fs.log('initial_sync_error '+type(exc).__name__)
        finally:
            fs.status['initializing'] = False
            desk.wake.set()


def remind(desk, window):
    """Only serialize access to the composer. Never wait for a task result."""
    with desk.db() as db:
        m = db.execute("""SELECT mid,chat,kind,resource,thread_id FROM messages WHERE notice='pending' AND NOT handled
                          ORDER BY stamp,rowid LIMIT 1""").fetchone()
    if not m or not window.ready.is_set():
        return False
    if desk.sync_recalls([(m['chat'],m['mid'])]):
        return True
    if m['thread_id']:
        desk.refresh_thread(m['chat'], m['thread_id'], live=True)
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
            if schedules.is_run(m):
                sky.notify(schedules.instruction(m))
            else:
                sky.notify()
            result = 'sent'
        except sky.Blocked as exc:
            if str(exc) in ('draft','closed','window','focus','accessibility'):
                result = 'pending'
            raise
        finally:
            with desk.db() as db:
                if m['chat'] is None and result == 'sent':
                    # A local review has no Feishu message or reply target.
                    db.execute("DELETE FROM messages WHERE mid=? AND chat IS NULL", (m['mid'],))
                else:
                    db.execute("UPDATE messages SET notice=? WHERE mid=? AND notice='sending'", (result,m['mid']))
    return True


def watch_recalls(desk):
    # The CLI event stream only exposes receive events. Reconcile outstanding
    # requests independently, including after downtime and while Skydive is busy.
    while os.getppid()>1:
        try:
            desk.sync_recalls()
        except Exception as exc:
            fs.log('recall_error '+type(exc).__name__)
        time.sleep(15)


def watch_threads(desk):
    """Rotate groups independently of the push listener and the Skydive composer."""
    positions = {}
    while os.getppid()>1:
        try:
            with desk.db() as db:
                chats = [r[0] for r in db.execute("""SELECT chat FROM rooms WHERE kind='group'
                         AND EXISTS(SELECT 1 FROM messages m WHERE m.chat=rooms.chat)""")
                         if desk.cfg.get('everyone') or r[0] in desk.cfg.get('groups', [])]
            for chat in chats:
                try:
                    positions[chat] = desk.poll_threads(chat, *positions.get(chat, ()))
                except Exception as exc:
                    fs.log('thread_poll_error '+type(exc).__name__)
                if len(chats)>1:
                    time.sleep(2)
        except Exception as exc:
            fs.log('thread_watch_error '+type(exc).__name__)
        time.sleep(60)


def main():
    os.umask(0o077)
    lock = open('service.lock','w')
    fcntl.flock(lock,fcntl.LOCK_EX)
    Path('pid').write_text(str(os.getppid()))
    if not fs.CONFIG.exists() and Path('setup-cli').is_file():
        import onboarding
        onboarding.run()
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
            if event.get('thread_id') and event['chat_type']=='group' and not fs.is_request(event,cfg):
                workers.submit(desk.refresh_thread,event['chat_id'],event['thread_id'],live=True)
            workers.submit(identify,event['message_id'])

    with desk.db() as db:
        if not db.execute('SELECT 1 FROM rooms').fetchone():
            previous = db.execute('SELECT mid FROM seen ORDER BY ts DESC LIMIT 1').fetchone()
            if previous:
                workers.submit(identify, previous['mid'], True)
    background(window.supervise)
    background(fs.watch,cfg,receive)
    background(watch_recalls,desk)
    if cfg.get('history'):
        background(watch_threads,desk)
    fs.log('service_start')
    first_install = sky.RULES.with_name('.rules-pending').is_file()
    while os.getppid()>1:
        desk.wake.clear()
        again = False
        try:
            with desk.db() as db:
                schedules.enqueue(db)
        except Exception as exc:
            fs.log('schedule_error '+type(exc).__name__)
        try:
            tree = sky.ax()
            fs.status['skydive'] = sky.readiness(tree)
            if first_install and window.ready.is_set() and fs.status['skydive'] == 'ready':
                first_install = False
                background(initialize_rules, desk)
            elif not fs.status.get('initializing') and sky.composer(tree) != 'draft':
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
        fs.status['rules_draft'] = bool(sky.recovery())
        fs.status['window'] = window.ready.is_set()
        tmp = Path('status.tmp')
        tmp.write_text(json.dumps(dict(fs.status, updated=int(time.time()))))
        tmp.replace('status.json')
        if not again:
            desk.wake.wait(2)


if __name__ == '__main__':
    main()
