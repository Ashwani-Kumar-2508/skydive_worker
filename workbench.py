"""Local message store and actions exposed to the bundled work window."""
import base64
import hashlib
import json
import re
import secrets
import sqlite3
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import sky
import transport as fs


class Feedback(Exception):
    """An error safe to display in the local window."""


def clean_name(value):
    name = re.sub(r'[\\/:,\x00-\x1f\u202a-\u202e\u2066-\u2069]', '_', value).strip(' .')
    return name[-75:] or 'attachment'


def media(text, kind):
    if kind in ('image', 'file'):
        found = re.search(r'\b(img_|file_)[A-Za-z0-9_-]+', text)
        if found:
            return found.group()
    return ''


def post_resources(body):
    """Feishu posts keep uploaded files separately from inline rich text."""
    result = {}

    def collect(part):
        if not isinstance(part, dict) or part.get('is_folder'):
            return
        for kind, field, prefix in [('image', 'image_key', 'img_'), ('file', 'file_key', 'file_')]:
            key = part.get(field)
            if not isinstance(key, str) or not re.fullmatch(prefix + r'[a-zA-Z0-9_-]+', key):
                continue
            name = clean_name(part.get('file_name') or ('image.png' if kind == 'image' else 'attachment'))
            # A changed list must not turn a stale click into a different download.
            ref = hashlib.sha256(key.encode()).hexdigest()[:24]
            if key not in result or part.get('file_name'):
                result[key] = dict(ref=ref, kind=kind, name=name, key=key)

    for field in ('content', 'content_v2'):
        for line in body.get(field) or []:
            if isinstance(line, list):
                for part in line:
                    collect(part)
    for part in body.get('files') or []:
        collect(part)
    return list(result.values())


def raw_message(row, cfg):
    body = json.loads(row['body']['content']) if not row.get('deleted') else {}
    kind = row['msg_type']
    author = row['sender']
    own = author['id'] in (cfg['app'], cfg['bot'])
    title = author.get('name') or author['id'][-8:]
    text = body.get('text') or body.get('file_name') or ('图片' if kind == 'image' else '['+kind+']')
    resource = body.get('image_key') or body.get('file_key') or ''
    if kind == 'post':
        resource = json.dumps(post_resources(body), ensure_ascii=False)
        lines = [body.get('title', '')]
        for line in body.get('content') or body.get('content_v2') or []:
            lines.append(''.join(p.get('text') or p.get('user_name') or '[媒体]' for p in line
                                 if not (p.get('image_key') or p.get('file_key'))))
        text = '\n'.join(lines).strip()
    for mention in row.get('mentions') or []:
        if mention.get('key'):
            text = text.replace(mention['key'], '@'+mention.get('name', ''))
    return dict(mid=row['message_id'], chat=row['chat_id'], sender=author['id'],
                author=cfg['name'] if own else title, own=int(own),
                stamp=int(row['create_time']), kind=kind, text='消息已撤回' if row.get('deleted') else text,
                resource=resource, parent=row.get('parent_id') or '')


def legacy_tasks(body):
    """Import only explicit completion markers. Leave ambiguous work in ToDo."""
    completed_section = False
    for raw in body.splitlines():
        text = raw.strip()
        if not text:
            continue
        heading = text.lstrip('# ').rstrip(':：').strip().lower()
        if heading in ('进行中', '待办', 'todo', '已完成'):
            completed_section = heading == '已完成'
            continue
        check = re.match(r'^(?:[-*] )?\[([ xX])\]\s*(.+)', text)
        if check:
            yield check[2], check[1].lower() == 'x'
        elif re.match(r'^已完成\s*[:：]', text):
            yield text, True
        elif re.match(r'^(?:进行中|待办|todo|进展|回复状态)\s*[:：]', text, re.I):
            yield text, False
        else:
            yield text, completed_section


class Desk:
    def __init__(self, cfg, path='messages.sqlite'):
        self.cfg, self.path = cfg, path
        self.control = threading.Lock()
        self.sending = threading.Lock()
        self.clear_ticket = None
        self.history_generation = 0
        self.wake = threading.Event()
        with self.db() as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS seen(mid TEXT PRIMARY KEY, ts REAL);
                CREATE TABLE IF NOT EXISTS rooms(
                    chat TEXT PRIMARY KEY, title TEXT, kind TEXT, cursor TEXT DEFAULT '');
                CREATE TABLE IF NOT EXISTS messages(
                    mid TEXT PRIMARY KEY, chat TEXT, sender TEXT, author TEXT, own INTEGER,
                    stamp INTEGER, kind TEXT, text TEXT, resource TEXT, parent TEXT,
                    notice TEXT DEFAULT '', handled INTEGER DEFAULT 0);
                CREATE INDEX IF NOT EXISTS timeline ON messages(chat,stamp);
                CREATE TABLE IF NOT EXISTS history_limits(
                    chat TEXT PRIMARY KEY, through_ms INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS removed_messages(mid TEXT PRIMARY KEY);
                CREATE TABLE IF NOT EXISTS journal_tasks(
                    id TEXT PRIMARY KEY NOT NULL, body TEXT NOT NULL,
                    version INTEGER NOT NULL, finished INTEGER NOT NULL DEFAULT 0);
                CREATE INDEX IF NOT EXISTS journal_status ON journal_tasks(finished);
                CREATE TABLE IF NOT EXISTS evolution(
                    id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL, version INTEGER NOT NULL);
                INSERT OR IGNORE INTO evolution VALUES(1,'',0);
                UPDATE messages SET notice='uncertain' WHERE notice='sending';
            """)

            # Move the previous single document exactly once, keeping its original
            # text locally so no information is lost during the conversion.
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='journal'").fetchone():
                for row in db.execute("SELECT body FROM journal ORDER BY id"):
                    for text, done in legacy_tasks(row['body'] or ''):
                        db.execute("INSERT INTO journal_tasks VALUES(?,?,1,?)",
                                   (secrets.token_hex(16), text, time.time_ns() if done else 0))
                db.execute("ALTER TABLE journal RENAME TO journal_legacy")

    def journal_list(self, done):
        query = ("SELECT id,body,version FROM journal_tasks WHERE finished>0 ORDER BY finished DESC"
                 if done else "SELECT id,body,version FROM journal_tasks WHERE finished=0 ORDER BY rowid")
        with self.db() as db:
            return [dict(row) for row in db.execute(query)]

    def save_task(self, req):
        task, body = req.get('task'), req.get('body')
        version, done = req.get('version'), req.get('done')
        if (not isinstance(task, str) or not re.fullmatch('[0-9a-f]{32}', task)
                or type(version) is not int or version < 0 or type(done) is not bool
                or not isinstance(body, str) or not body.strip() or '\x00' in body):
            raise Feedback('请填写有效的工作日志。')
        finished = time.time_ns() if done else 0
        with self.db() as db:
            if version == 0:
                result = db.execute('INSERT OR IGNORE INTO journal_tasks VALUES(?,?,1,?)',
                                    (task, body, finished))
            else:
                result = db.execute("""UPDATE journal_tasks SET body=?,finished=?,version=version+1
                                       WHERE id=? AND version=?""", (body, finished, task, version))
            if not result.rowcount:
                raise Feedback('这条日志已更新，请保留草稿并核对最新内容。')
        return version + 1

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def insert(db, m):
        db.execute("""INSERT OR IGNORE INTO messages
            (mid,chat,sender,author,own,stamp,kind,text,resource,parent)
            VALUES(:mid,:chat,:sender,:author,:own,:stamp,:kind,:text,:resource,:parent)""", m)

    def receive(self, event):
        if not fs.accept(event, self.cfg):
            return False
        mid, chat, uid = event['message_id'], event['chat_id'], event['sender_id']
        kind, text = event.get('message_type', 'text'), event.get('content') or ''
        name = event.get('sender_name') or uid[-8:]
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            if self.was_cleared(db, chat, mid, int(event['create_time'])):
                return False
            if not db.execute('INSERT OR IGNORE INTO seen VALUES(?,?)', (mid, time.time())).rowcount:
                return False
            title = name if event['chat_type']=='p2p' else '群聊 '+chat[-6:]
            db.execute('INSERT OR IGNORE INTO rooms(chat,title,kind) VALUES(?,?,?)',
                       (chat, title, event['chat_type']))
            self.insert(db, dict(mid=mid, chat=chat, sender=uid, author=name, own=0,
                                  stamp=int(event['create_time']), kind=kind, text=text,
                                  resource=media(text, kind), parent=event.get('reply_to') or ''))
            db.execute("UPDATE messages SET notice='pending' WHERE mid=?", (mid,))
            db.execute("""UPDATE rooms SET cursor='' WHERE chat=? AND cursor='end'
                          AND chat IN (SELECT chat FROM history_limits)""", (chat,))
        self.wake.set()
        return True

    def identify(self, mid, migrate=False):
        """Resolve display names for the triggering message only."""
        fs.verify(self.cfg)
        item = fs.invoke(['im', '+messages-mget', '--as', 'bot', '--message-ids', mid,
                          '--no-reactions'])['data']['messages'][0]
        if item['message_id'] != mid:
            return
        chat, sender = item['chat_id'], item['sender']
        name = sender.get('name') or sender['id'][-8:]
        with self.db() as db:
            room = db.execute('SELECT * FROM rooms WHERE chat=?', (chat,)).fetchone()
            if not room:
                # Migrate only the original owner's existing private conversation.
                if not migrate or sender['id'] != self.cfg['owner'] or not db.execute(
                        'SELECT 1 FROM seen WHERE mid=?', (mid,)).fetchone():
                    return
                db.execute("INSERT OR IGNORE INTO rooms(chat,title,kind) VALUES(?,?,'p2p')", (chat,name))
                return
            db.execute('UPDATE messages SET author=? WHERE sender=? AND chat=?', (name,sender['id'],chat))
        title = name if room['kind']=='p2p' else fs.get('im/v1/chats/'+chat).get('name')
        if title:
            with self.db() as db:
                db.execute('UPDATE rooms SET title=? WHERE chat=?', (title,chat))

    def load_post(self, chat, mid):
        """Resolve the original post even when event delivery only contained text."""
        m = self.target(chat, mid)
        if m['kind'] != 'post' or not fs.MID.fullmatch(mid):
            raise Feedback('请选择图片或附件')
        fs.verify(self.cfg)
        row = fs.get('im/v1/messages/'+mid, user_id_type='open_id')['items'][0]
        if (row['message_id'] != mid or row['chat_id'] != chat or row['msg_type'] != 'post'
                or row['sender']['id'] != m['sender']):
            raise Feedback('附件不属于当前会话')
        post = raw_message(row, self.cfg)
        with self.db() as db:
            # Never recreate a message cleared during the network request.
            db.execute("""UPDATE messages SET resource=?,text=?
                          WHERE mid=? AND chat=? AND kind='post' AND resource IS ?""",
                       (post['resource'], post['text'], mid, chat, m['resource']))

    @staticmethod
    def evolution(db):
        return dict(db.execute('SELECT body,version FROM evolution WHERE id=1').fetchone())

    def snapshot(self, chat, count):
        with self.db() as db:
            rooms = db.execute("""SELECT r.chat,r.title,r.kind,r.cursor!='end' AS more,
                MAX(m.stamp) AS stamp, SUM(m.notice!='' AND NOT m.handled) AS unread,
                (SELECT text FROM messages WHERE chat=r.chat ORDER BY stamp DESC,rowid DESC LIMIT 1) AS preview
                FROM rooms r LEFT JOIN messages m ON r.chat=m.chat GROUP BY r.chat ORDER BY stamp DESC""")
            rooms = [dict(r) for r in rooms]
            rows = db.execute("""SELECT m.mid,m.stamp,m.kind,m.text,
                CASE WHEN m.parent IN (SELECT mid FROM removed_messages) THEN '' ELSE m.parent END AS parent,
                m.own,m.author,m.handled,
                m.notice,m.resource,q.text AS quoted,
                (NOT m.own AND (m.notice!='' OR r.kind='p2p')) AS canreply
                FROM messages m JOIN rooms r ON r.chat=m.chat
                LEFT JOIN messages q ON m.parent=q.mid AND m.chat=q.chat
                WHERE m.chat=? ORDER BY m.stamp DESC,m.rowid DESC LIMIT ?""", (chat, count+1)).fetchall()
            messages = []
            for row in reversed(rows[:count]):
                item = dict(row)
                resource = item.pop('resource')
                item['media'] = bool(resource)
                if item['kind'] == 'post':
                    files = json.loads(resource) if resource else []
                    item['media'] = bool(files)
                    item['needsPost'] = not resource
                    item['attachments'] = [dict(ref=f['ref'], kind=f['kind'], name=f['name']) for f in files]
                messages.append(item)
            return dict(name=self.cfg['name'], status=fs.status.copy(), synced=sky.synced(self.evolution(db)['body']),
                        rooms=rooms, more=len(rows)>count, chat=chat,
                        messages=messages)

    def preview_clear(self):
        with self.sending, self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            through_ms = int(time.time()*1000)
            row = db.execute("""SELECT COUNT(*), MAX(rowid),
                COUNT(CASE WHEN notice!='' AND NOT handled THEN 1 END) FROM messages""").fetchone()
            token = secrets.token_hex(16)
            self.clear_ticket = (token, row[1], through_ms) if row[0] else None
            return dict(token=token, count=row[0], pending=row[2])

    @staticmethod
    def was_cleared(db, chat, mid, stamp):
        # Feishu and the local clock can disagree, especially for outgoing messages.
        return db.execute("""SELECT 1 WHERE EXISTS (SELECT 1 FROM removed_messages WHERE mid=?)
            OR EXISTS (SELECT 1 FROM history_limits WHERE chat=? AND through_ms>=?)""",
                          (mid, chat, stamp)).fetchone() is not None

    @staticmethod
    def purge(db, last, through_ms):
        # Store only deletion boundaries and IDs, never message bodies or resource keys.
        db.execute("""INSERT INTO history_limits(chat,through_ms)
            SELECT chat, ? FROM rooms WHERE true
            ON CONFLICT(chat) DO UPDATE SET through_ms=MAX(through_ms,excluded.through_ms)""",
                   (through_ms,))
        db.execute("""INSERT OR IGNORE INTO removed_messages(mid)
            SELECT mid FROM messages WHERE rowid<=?""", (last,))
        deleted = db.execute('DELETE FROM messages WHERE rowid<=?', (last,)).rowcount
        db.execute("""UPDATE rooms SET cursor=CASE WHEN EXISTS
            (SELECT 1 FROM messages WHERE messages.chat=rooms.chat) THEN '' ELSE 'end' END""")
        return deleted

    def clear_history(self, token):
        # Serialize with outgoing replies and reminders, but keep accepting new events.
        with self.sending, self.control, self.db() as db:
            if not self.clear_ticket or self.clear_ticket[0] != token:
                raise Feedback('清空确认已失效，请重新操作。')
            _, last, through_ms = self.clear_ticket
            self.clear_ticket = None
            db.execute('PRAGMA secure_delete=ON')
            db.execute('BEGIN IMMEDIATE')
            # New messages received while the confirmation was open have higher rowids.
            deleted = self.purge(db, last, through_ms)
            self.history_generation += 1
            return deleted

    def history(self, chat, parent=''):
        generation = self.history_generation
        with self.db() as db:
            room = db.execute("""SELECT r.*,h.through_ms FROM rooms r
                LEFT JOIN history_limits h ON h.chat=r.chat WHERE r.chat=?""", (chat,)).fetchone()
            if not room:
                raise Feedback('会话不存在')
            if parent and db.execute('SELECT 1 FROM removed_messages WHERE mid=?', (parent,)).fetchone():
                raise Feedback('引用的消息已清空。')
            if parent and not db.execute('SELECT 1 FROM messages WHERE parent=? AND chat=?',
                                         (parent, chat)).fetchone():
                raise Feedback('引用不属于这个会话')
        cursor = room['cursor']
        if not parent and cursor == 'end':
            return
        fs.verify(self.cfg)
        try:
            if parent and fs.MID.fullmatch(parent):
                data = fs.get('im/v1/messages/'+parent, user_id_type='open_id')
            else:
                params = dict(container_id_type='chat',container_id=chat, sort_type='ByCreateTimeDesc',
                              page_size=30, user_id_type='open_id')
                if room['through_ms'] is not None:
                    params['start_time'] = str(room['through_ms'] // 1000)
                if cursor:
                    params['page_token'] = cursor
                data = fs.get('im/v1/messages', **params)
        except Exception as exc:
            if room['kind']=='group':
                raise Feedback('群记录不可用，请检查机器人入群状态和 im:message.group_msg 权限。') from exc
            raise Feedback('获取飞书记录失败，请检查应用权限和连接。') from exc
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            if generation != self.history_generation:
                return
            reached_limit = False
            for row in data.get('items') or []:
                if row['chat_id'] != chat or not fs.MID.fullmatch(row['message_id']):
                    continue
                stamp = int(row['create_time'])
                if self.was_cleared(db, chat, row['message_id'], stamp):
                    if room['through_ms'] is not None and stamp <= room['through_ms']:
                        reached_limit = True
                    continue
                m = raw_message(row, self.cfg)
                if room['kind']=='p2p' and not m['own']:
                    m['author'] = room['title']
                self.insert(db, m)
                db.execute("""UPDATE messages SET text=?,resource=?,kind=?,parent=?,stamp=? WHERE mid=? AND chat=?""",
                           (m['text'],m['resource'],m['kind'],m['parent'],m['stamp'],m['mid'],chat))
            if not parent:
                token = data['page_token'] if data.get('has_more') and not reached_limit else 'end'
                db.execute("UPDATE rooms SET cursor=? WHERE chat=?", (token,chat))

    def target(self, chat, mid):
        with self.db() as db:
            m = db.execute('SELECT * FROM messages WHERE mid=? AND chat=?', (mid, chat)).fetchone()
            if not m:
                raise Feedback('请重新选择本会话中的消息。')
            return m

    def send(self, req):
        with self.sending:
            return self._send(req)

    def _send(self, req):
        chat, mid = req['chat'], req['mid']
        m = self.target(chat, mid)
        with self.db() as db:
            private = db.execute("SELECT 1 FROM rooms WHERE chat=? AND kind='p2p'", (chat,)).fetchone()
        if m['own'] or (not m['notice'] and not private):
            raise Feedback('请先选择一条收到的私聊或 @ 消息。')
        key = req['key']
        if not re.fullmatch('[a-zA-Z0-9-]{16,48}', key):
            raise Feedback('发送标识无效')
        kind = req['kind']
        with tempfile.TemporaryDirectory() as tmp:
            fs.verify(self.cfg)
            if kind == 'text':
                text = req['text'].strip()
                if not 0 < len(text) <= 4000:
                    raise Feedback('请输入 1 至 4000 个字符')
                sent = fs.reply(mid, key, text=text)
            elif kind in ('image','file'):
                text = clean_name(req['filename'])
                limit = (10 if kind=='image' else 25)*1024*1024
                data = base64.b64decode(req['data'],validate=True)
                if not 0 < len(data) <= limit:
                    raise Feedback('图片最大 10 MB，附件最大 25 MB。')
                (Path(tmp)/text).write_bytes(data)
                sent = fs.reply(mid, key, filename=text, kind=kind, cwd=tmp)
            else:
                raise Feedback('不支持该消息类型')
            with self.db() as db:
                self.insert(db, dict(mid=sent,chat=chat,sender=self.cfg['bot'],author=self.cfg['name'],
                                     own=1,stamp=int(time.time()*1000),kind=kind,text=text,resource='',parent=mid))
                # Keep the original request pending if a later attachment fails.
                if not req.get('more'):
                    db.execute('UPDATE messages SET handled=1 WHERE mid=? AND chat=?', (mid,chat))
            return sent

    def download(self, chat, mid, ref=None):
        m = self.target(chat, mid)
        kind, key = m['kind'], m['resource']
        if kind == 'post':
            attachment = next((f for f in json.loads(key or '[]') if f['ref'] == ref), None)
            if not attachment:
                raise Feedback('无法定位附件，请核对原消息。')
            kind, key, filename = attachment['kind'], attachment['key'], attachment['name']
        elif kind in ('image', 'file') and ref is None:
            filename = clean_name(m['text']) if kind == 'file' else 'image.png'
        else:
            raise Feedback('请选择图片或附件')
        fs.verify(self.cfg)
        if not key:
            row = fs.get('im/v1/messages/'+mid)['items'][0]
            if row['chat_id'] != chat or row['message_id'] != mid:
                raise Feedback('附件不属于当前会话')
            key = raw_message(row, self.cfg)['resource']
        if not re.fullmatch(r'(img|file)_[a-zA-Z0-9_-]+', key):
            raise Feedback('无法定位附件，请核对原消息。')
        with tempfile.TemporaryDirectory() as tmp:
            fs.invoke(['im','+messages-resources-download','--as','bot','--message-id',mid,
                       '--file-key',key,'--type',kind,'--output','./received.bin'], cwd=tmp, timeout=100)
            path = Path(tmp)/'received.bin'
            if path.stat().st_size > 25*1024*1024:
                raise Feedback('附件超过本地 25 MB 限制，请在飞书中下载。')
            return dict(filename=filename, data=base64.b64encode(path.read_bytes()).decode())

    def action(self, r):
        op, chat = r['op'], r.get('chat', '')
        if op == 'state':
            return self.snapshot(chat, max(50, min(int(r.get('count',50)), 5000)))
        if op == 'history':
            return self.history(chat, r.get('parent',''))
        if op == 'preview_clear':
            return self.preview_clear()
        if op == 'clear_history':
            return self.clear_history(r.get('token'))
        if op == 'journal_list':
            return self.journal_list(r.get('done') is True)
        if op == 'journal_save':
            return self.save_task(r)
        if op == 'rules':
            with self.control, self.db() as db:
                prefs = sky.preferences()
                prefs['evolution'] = self.evolution(db)
                body = prefs['evolution']['body']
                # Legacy documents may be over budget. Let the owner edit all three
                # drafts before approving the first injection of previously local data.
                prefs['migrating'] = bool(body.strip()) and sky.synced() and not sky.synced(body)
                return prefs
        if op == 'save_evolution':
            # Never accept protected fields from an unauthenticated memory edit.
            if set(r) - {'id', 'op', 'body', 'version'}:
                raise Feedback('这里只能修改自进化记忆。')
            body = r.get('body')
            if not isinstance(body, str) or '\x00' in body or type(r.get('version')) is not int:
                raise Feedback('记忆文档格式有误。')
            if sky.CREDENTIAL.search(body):
                raise Feedback('记忆中疑似有凭据，请移除后再保存。')
            with self.control, self.db() as db:
                old = self.evolution(db)
                if old['version'] != r['version']:
                    raise Feedback('记忆已有新版本，请先复制草稿再重新打开。')
                prefs = sky.preferences()
                body = body.strip()
                sky.sync(prefs['value'], prefs['memory'], prefs['revision'],
                         current_evolution=old['body'], evolution=body, memory_only=True)
                db.execute('UPDATE evolution SET body=?, version=version+1 WHERE id=1', (body,))
            return r['version'] + 1
        if op == 'save':
            with self.control, self.db() as db:
                current = self.evolution(db)
                draft = r.get('migration')
                body = current['body']
                if draft is not None:
                    if (not body.strip() or not sky.synced() or sky.synced(body)
                            or current['version'] != draft['version']):
                        raise Feedback('记忆版本已更新，请核对后再同步。')
                    body = draft['body'].strip()
                sky.sync(r['value'], r['memory'], r['revision'],
                         current_evolution=current['body'], evolution=body)
                if draft is not None:
                    db.execute('UPDATE evolution SET body=?, version=version+1 WHERE id=1', (body,))
            return
        if op == 'send':
            try:
                return self.send(r)
            except Feedback:
                raise
            except Exception as exc:
                raise Feedback('未确认发送成功，请核对飞书后重试。草稿已保留。') from exc
        if op == 'load_post':
            return self.load_post(chat, r['mid'])
        if op == 'download':
            return self.download(chat, r['mid'], r.get('ref'))
        raise Feedback('操作不可用')
