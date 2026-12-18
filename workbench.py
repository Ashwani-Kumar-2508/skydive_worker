"""Local message store and actions exposed to the bundled work window."""
import base64
import hashlib
import html
import json
import re
import secrets
import sqlite3
import subprocess
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import schedules
import sky
import transport as fs


FILE_LIMIT = 30 * 1024 * 1024
IMAGE_LIMIT = 10 * 1024 * 1024


class Feedback(Exception):
    """An error safe to display in the local window."""


# Only a standalone @name is a request to notify someone. Leave addresses,
# URL paths, and prose such as "请 @ 我" alone.
MENTION = re.compile(r'(?:^|(?<=[\s，。！？、：；（【「“(,;:\u3400-\u9fff]))[@＠](?=[^\s@＠，。！？、：；])')


def group_text(text, roster, bot):
    """Resolve names against this group only. Never persist or display the wire markup."""
    if re.search(r'<at\s', text, re.I):
        raise Feedback('请用 @成员全名，不要粘贴飞书标签。')
    if not MENTION.search(text):
        return text
    try:
        people, partial = roster()
    except (RuntimeError, OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError) as exc:
        raise Feedback('无法核对群成员，未发送文字。请检查连接和群成员权限。') from exc
    if partial:
        raise Feedback('群成员名单不完整，无法核对 @ 对象。文字未发送。')
    names = {}
    for name, _, uid in people:
        names.setdefault(name, set()).add(uid)
    parts, pos = [], 0
    for match in MENTION.finditer(text):
        if match.start() < pos:
            continue
        start = match.end()
        # A full name may contain spaces, e.g. Alex and Alex Chen in the same room.
        name = max((n for n in names if text.startswith(n, start)), key=len, default='')
        end = start + len(name)
        if not name or re.match(r'[\w-]|\.\w', text[end:]):
            raise Feedback('未匹配到群成员。请从「群成员」插入全名，普通文字请在 @ 后加空格。')
        if len(names[name]) != 1:
            raise Feedback('群里有同名成员，无法确定 @ 对象。文字未发送。')
        uid = next(iter(names[name]))
        if not fs.USER.fullmatch(uid) or uid == bot:
            raise Feedback('无法提及自己或身份未核实的成员。文字未发送。')
        parts.extend((text[pos:match.start()], f'<at user_id="{uid}">{html.escape(name)}</at>'))
        pos = end
    return ''.join(parts) + text[pos:]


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
    kind = row.get('msg_type') or 'text'
    author = row.get('sender') or {'id':''}
    own = author['id'] in (cfg.get('app'), cfg['bot'])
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
    for mention in sorted(row.get('mentions') or [], key=lambda m: -len(m.get('key') or '')):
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
        self.started_ms = int(time.time()*1000)
        self.thread_lock = threading.Lock()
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
                CREATE INDEX IF NOT EXISTS by_sender ON messages(chat,sender);
                CREATE TABLE IF NOT EXISTS history_limits(
                    chat TEXT PRIMARY KEY, through_ms INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS removed_messages(mid TEXT PRIMARY KEY);
                CREATE TABLE IF NOT EXISTS journal_tasks(
                    id TEXT PRIMARY KEY NOT NULL, body TEXT NOT NULL,
                    version INTEGER NOT NULL, finished INTEGER NOT NULL DEFAULT 0);
                CREATE INDEX IF NOT EXISTS journal_status ON journal_tasks(finished);
                CREATE TABLE IF NOT EXISTS journal_archives(
                    id TEXT PRIMARY KEY NOT NULL, summary TEXT NOT NULL, created INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS evolution(
                    id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL, version INTEGER NOT NULL);
                INSERT OR IGNORE INTO evolution VALUES(1,'',0);
                UPDATE messages SET notice='uncertain' WHERE notice='sending';
            """)

            # Move the previous single document exactly once, keeping its original
            # text locally so no information is lost during the conversion.
            db.execute("BEGIN IMMEDIATE")
            fields = {r['name'] for r in db.execute('PRAGMA table_info(messages)')}
            for field in ('thread_id', 'thread_root'):
                if field not in fields:
                    db.execute(f"ALTER TABLE messages ADD COLUMN {field} TEXT DEFAULT ''")
            schedules.initialize(db)
            columns = {r['name'] for r in db.execute('PRAGMA table_info(journal_tasks)')}
            if 'updated' not in columns:
                db.execute('ALTER TABLE journal_tasks ADD COLUMN updated INTEGER')
                # Old open tasks did not store edit times. Never show migration time as an edit.
                db.execute('UPDATE journal_tasks SET updated=finished WHERE finished>0')
            if 'archive' not in columns:
                db.execute('ALTER TABLE journal_tasks ADD COLUMN archive TEXT REFERENCES journal_archives(id)')
                db.execute('ALTER TABLE journal_tasks ADD COLUMN archived_local TEXT')
                db.execute('CREATE INDEX journal_batch ON journal_tasks(archive,finished)')
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='journal'").fetchone():
                for row in db.execute("SELECT body FROM journal ORDER BY id"):
                    for text, done in legacy_tasks(row['body'] or ''):
                        db.execute("INSERT INTO journal_tasks(id,body,version,finished) VALUES(?,?,1,?)",
                                   (secrets.token_hex(16), text, int(done)))
                db.execute("ALTER TABLE journal RENAME TO journal_legacy")
            if 'source_mid' not in columns:
                db.execute('ALTER TABLE journal_tasks ADD COLUMN source_mid TEXT')
                db.execute('ALTER TABLE journal_tasks ADD COLUMN observed INTEGER')
            db.execute("""UPDATE journal_tasks SET observed=? WHERE updated IS NULL
                          AND finished=0 AND observed IS NULL""", (time.time_ns(),))

    def journal_list(self, done):
        order = 'finished>0 ORDER BY finished DESC,rowid DESC' if done else 'finished=0 ORDER BY rowid'
        with self.db() as db:
            return [dict(row) for row in db.execute(
                'SELECT id,body,version,updated/1000000 AS updated, observed/1000000 AS observed, '
                'source_mid AS source FROM journal_tasks '
                'WHERE archive IS NULL AND '+order)]

    def task_origin(self, task):
        with self.db() as db:
            source = db.execute("""SELECT m.mid,m.chat,m.stamp FROM journal_tasks t
                JOIN messages m ON t.source_mid=m.mid JOIN rooms r ON m.chat=r.chat
                WHERE t.id=? AND t.finished=0 AND t.archive IS NULL AND NOT m.own AND m.kind!='recalled'
                AND (m.notice!='' OR r.kind='p2p')""", (task,)).fetchone()
            if not source or not fs.MID.fullmatch(source['mid']):
                raise Feedback('找不到原消息，请核对发起人和会话。')
            count = db.execute('SELECT COUNT(*) FROM messages WHERE chat=? AND stamp>=?',
                               (source['chat'],source['stamp'])).fetchone()[0]
            return dict(chat=source['chat'],mid=source['mid'],count=count)

    def archive_tasks(self, req):
        summary = req.get('summary')
        if not isinstance(summary, str) or not summary.strip() or '\x00' in summary:
            raise Feedback('请先填写工作总结。')
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            current = dict(db.execute("""SELECT id,version FROM journal_tasks
                                         WHERE archive IS NULL AND finished>0""").fetchall())
            if not current or current != req.get('versions'):
                raise Feedback('已完成的工作有变化，请核对列表后重新提交。总结草稿已保留。')
            key = secrets.token_hex(16)
            db.execute('INSERT INTO journal_archives VALUES(?,?,?)', (key,summary.strip(),time.time_ns()))
            # Pin each local date at archive time, even if the Mac later changes time zones.
            db.execute("""UPDATE journal_tasks SET archive=?,
                          archived_local=strftime('%Y-%m-%d %H:%M:%S',updated/1000000000,'unixepoch','localtime')
                          WHERE archive IS NULL AND finished>0""", (key,))
            return key

    def archives(self, key=None):
        with self.db() as db:
            if key is None:
                return [dict(row) for row in db.execute("""
                    SELECT a.id,substr(min(t.archived_local),1,10) AS first,
                           substr(max(t.archived_local),1,10) AS last
                    FROM journal_archives a JOIN journal_tasks t ON t.archive=a.id
                    GROUP BY a.id ORDER BY a.created DESC,a.rowid DESC""")]
            summary = db.execute('SELECT summary FROM journal_archives WHERE id=?', (key,)).fetchone()
            if not summary:
                raise Feedback('找不到这份工作归档。')
            items = db.execute("""SELECT archived_local AS stamp,body FROM journal_tasks
                                  WHERE archive=? ORDER BY archived_local IS NULL,archived_local,finished,rowid""",
                               (key,))
            return dict(summary=summary[0],items=[dict(r) for r in items])

    def save_task(self, req):
        task, body = req.get('task'), req.get('body')
        version, done = req.get('version'), req.get('done')
        if (not isinstance(task, str) or not re.fullmatch('[0-9a-f]{32}', task)
                or type(version) is not int or version < 0 or type(done) is not bool
                or not isinstance(body, str) or not body.strip() or '\x00' in body):
            raise Feedback('请填写有效的工作日志。')
        updated = time.time_ns()
        finished = updated if done else 0
        with self.db() as db:
            if version == 0:
                # Only link a request explicitly selected when creating the task.
                source = req.get('source')
                if not (isinstance(source, str) and fs.MID.fullmatch(source) and db.execute(
                        """SELECT 1 FROM messages m JOIN rooms r USING(chat) WHERE mid=? AND chat=?
                           AND NOT own AND m.kind!='recalled' AND (notice!='' OR r.kind='p2p')""",
                        (source,req.get('originChat'))).fetchone()):
                    source = None
                result = db.execute("""INSERT OR IGNORE INTO journal_tasks
                                       (id,body,version,finished,updated,source_mid)
                                       VALUES(?,?,1,?,?,?)""", (task,body,finished,updated,source))
            else:
                result = db.execute("""UPDATE journal_tasks SET body=?,finished=?,updated=?,version=version+1
                                       WHERE id=? AND version=? AND archive IS NULL""",
                                    (body,finished,updated,task,version))
            if not result.rowcount:
                raise Feedback('这条日志已更新，请保留草稿并核对最新内容。')
        return dict(version=version+1, updated=updated//1000000)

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

    @staticmethod
    def mark_recalled(db, chat, mid):
        # Keep a tombstone so a delayed receive/history result cannot revive a request.
        return db.execute("""UPDATE messages SET notice='',handled=1,kind='recalled',
                          text='消息已撤回',resource='',parent=''
                          WHERE mid=? AND chat=? AND kind!='recalled'""",(mid,chat)).rowcount

    def sync_recalls(self, targets=None, *, verified=False):
        if targets is None:
            with self.db() as db:
                targets = [tuple(row) for row in db.execute("""
                    SELECT chat,mid FROM messages WHERE notice!='' AND NOT handled
                    AND NOT own AND mid GLOB 'om_*' ORDER BY stamp""")]
        targets = [(chat,mid) for chat,mid in targets if fs.MID.fullmatch(mid) and fs.CHAT.fullmatch(chat or '')]
        if not targets:
            return set()
        removed = set()
        try:
            if not verified:
                fs.verify(self.cfg)
            for i in range(0,len(targets),50):
                found = fs.recalled(targets[i:i+50])
                if found:
                    with self.db() as db:
                        for chat,mid in found:
                            self.mark_recalled(db,chat,mid)
                    removed.update(found)
        except (OSError, RuntimeError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
            # A failed lookup is not evidence of withdrawal. Preserve normal delivery.
            fs.log('recall_lookup_error '+type(exc).__name__)
        return removed

    def receive(self, event):
        if not fs.accept(event, self.cfg):
            return False
        request = fs.is_request(event, self.cfg)
        mid, chat, uid = event['message_id'], event['chat_id'], event['sender_id']
        kind, text = event.get('message_type', 'text'), event.get('content') or ''
        name = event.get('sender_name') or uid[-8:]
        thread = event.get('thread_id') or ''
        if event['chat_type'] != 'group' or not fs.THREAD.fullmatch(thread):
            thread = ''
        root = (event.get('root_id') or event.get('reply_to') or mid) if thread else ''
        parent = root if root and root != mid else event.get('reply_to') or ''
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
                                  resource=media(text, kind), parent=parent))
            if thread:
                db.execute("""UPDATE messages SET thread_id=?,thread_root=?,parent=?
                              WHERE mid=? AND chat=? AND kind!='recalled' AND thread_id=''""",
                           (thread,root,parent,mid,chat))
            if request:
                request = bool(db.execute("""UPDATE messages SET notice='pending' WHERE mid=? AND chat=?
                                          AND own=0 AND kind!='recalled'""", (mid,chat)).rowcount)
            db.execute("""UPDATE rooms SET cursor='' WHERE chat=? AND cursor='end'
                          AND chat IN (SELECT chat FROM history_limits)""", (chat,))
        if request:
            self.wake.set()
        return True

    def identify(self, mid, migrate=False):
        """Resolve the sender and room without reading the conversation history."""
        if not migrate:
            # Reuse names from this room for ordinary conversation. Avoid running
            # three CLI processes per message in an active group.
            with self.db() as db:
                msg = db.execute("""SELECT m.chat,m.sender,m.author,m.notice,r.title FROM messages m
                                   JOIN rooms r USING(chat) WHERE mid=?""", (mid,)).fetchone()
                if not msg:
                    return
                if not msg['notice'] and msg['title'] != '群聊 '+msg['chat'][-6:]:
                    if msg['author'] != msg['sender'][-8:]:
                        return
                    known = db.execute("""SELECT author FROM messages WHERE chat=? AND sender=?
                                          AND author!=? AND author!='' ORDER BY rowid DESC LIMIT 1""",
                                       (msg['chat'], msg['sender'], msg['author'])).fetchone()
                    if known:
                        db.execute('UPDATE messages SET author=? WHERE mid=?', (known['author'], mid))
                        return
        fs.verify(self.cfg)
        item = fs.invoke(['im', '+messages-mget', '--as', 'bot', '--message-ids', mid,
                          '--no-reactions'])['data']['messages'][0]
        if item['message_id'] != mid:
            return
        if item.get('deleted') is True:
            with self.db() as db:
                self.mark_recalled(db,item['chat_id'],mid)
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
        if row.get('deleted') is True and row['message_id']==mid and row['chat_id']==chat:
            with self.db() as db:
                self.mark_recalled(db,chat,mid)
            raise Feedback('原消息已撤回，无需回复。')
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
                (NOT m.own AND m.kind!='recalled' AND (m.notice!='' OR r.kind='p2p')) AS canreply
                FROM messages m JOIN rooms r ON r.chat=m.chat
                LEFT JOIN messages q ON m.parent=q.mid AND m.chat=q.chat
                WHERE m.chat=? ORDER BY m.stamp DESC,m.rowid DESC LIMIT ?""", (chat, count+1)).fetchall()
            messages = []
            for row in reversed(rows[:count]):
                item = dict(row)
                resource = item.pop('resource')
                item['media'] = bool(resource) and not schedules.is_run(item)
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
                COUNT(CASE WHEN notice!='' AND NOT handled THEN 1 END) FROM messages WHERE chat IS NOT NULL""").fetchone()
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
            SELECT mid FROM messages WHERE chat IS NOT NULL AND rowid<=?""", (last,))
        db.execute("""UPDATE journal_tasks SET source_mid=NULL WHERE source_mid IN
                      (SELECT mid FROM messages WHERE chat IS NOT NULL AND rowid<=?)""", (last,))
        deleted = db.execute('DELETE FROM messages WHERE chat IS NOT NULL AND rowid<=?', (last,)).rowcount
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

    def _merge_context(self, db, m):
        """Insert or refresh context without reopening work or resurrecting a recall."""
        self.insert(db, m)
        db.execute("""UPDATE messages SET text=:text,resource=:resource,kind=:kind,parent=:parent,
                      stamp=:stamp,author=CASE WHEN coalesce(author,'')='' OR author=substr(sender,-8)
                                              THEN :author ELSE author END
                      WHERE mid=:mid AND chat=:chat AND kind!='recalled'""", m)

    def _thread_names(self, chat, rows):
        with self.db() as db:
            names = {r[0]:r[1] for r in db.execute("""SELECT DISTINCT sender,author FROM messages
                WHERE chat=? AND author!='' AND author!=substr(sender,-8)""",(chat,))}
        if any(not m['own'] and m['sender'] not in names and m['author']==m['sender'][-8:] for m in rows):
            try:
                data = self._member_data(chat)
                for person in (data.get('users') or []) + (data.get('bots') or []):
                    for key in ('member_id','app_id'):
                        if person.get(key) and person.get('name'):
                            names[person[key]] = person['name']
            except (OSError, RuntimeError, KeyError, ValueError, TypeError, subprocess.TimeoutExpired):
                pass  # Names are optional. Keep the same fallback as normal group history.
        return names

    def _new_thread_request(self, row):
        # A bot can miss a push event. Only recover new, explicitly addressed user
        # messages, never historical @s, edits, other apps, or plain display text.
        if (int(row['create_time']) <= self.started_ms or row.get('updated')
                or row.get('deleted') or row['sender'].get('sender_type') != 'user'):
            return False
        # History uses app_id for a bot, while the event CLI returns its open_id.
        mentions = [dict(id=self.cfg['bot']) for a in row.get('mentions') or []
                    if a.get('id') and a['id'] in (self.cfg['bot'],self.cfg.get('app'))]
        event = dict(type='im.message.receive_v1', chat_type='group', chat_id=row['chat_id'],
            message_id=row['message_id'], sender_type='user', sender_id=row['sender']['id'],
            create_time=row['create_time'], mentions=mentions)
        return fs.is_request(event,self.cfg) and fs.accept(event,self.cfg)

    def sync_thread(self, chat, thread, *, live=False):
        """Merge one complete thread into the group timeline, with no separate view."""
        if not thread or not self.cfg.get('history') or not fs.THREAD.fullmatch(thread):
            return
        generation = self.history_generation
        with self.thread_lock:
            with self.db() as db:
                if not db.execute("SELECT 1 FROM rooms WHERE chat=? AND kind='group'", (chat,)).fetchone():
                    return
            fs.verify(self.cfg)
            rows = fs.thread_messages(chat, thread)
            if not rows:
                return
            # A thread head may itself quote an earlier message outside the thread.
            # Its own root_id is NOT the target of the replies inside this thread.
            head = rows[0]
            root = head['message_id']
            if int(head.get('thread_message_position',-1)) >= 0:
                root = head.get('root_id') or head.get('parent_id')
            if not fs.MID.fullmatch(root or ''):
                raise ValueError('missing thread root')
            messages = [raw_message(row, self.cfg) for row in rows]
            names = self._thread_names(chat, messages)
            wake = False
            with self.db() as db:
                db.execute('BEGIN IMMEDIATE')
                if generation != self.history_generation:
                    return
                cleared_root = False
                for row,m in zip(rows,messages):
                    mid = m['mid']
                    if self.was_cleared(db,chat,mid,m['stamp']):
                        if mid == root:
                            cleared_root = True
                        continue
                    if mid != root:
                        m['parent'] = '' if cleared_root else root
                    if not m['own']:
                        m['author'] = names.get(m['sender'],m['author'])
                    self._merge_context(db,m)
                    db.execute('UPDATE messages SET thread_id=?,thread_root=? WHERE chat=? AND mid=?',
                               (thread,root,chat,mid))
                    if row.get('deleted') is True:
                        self.mark_recalled(db,chat,mid)
                    elif live and self._new_thread_request(row) and db.execute(
                            'INSERT OR IGNORE INTO seen VALUES(?,?)',(mid,time.time())).rowcount:
                        if db.execute("""UPDATE messages SET notice='pending' WHERE chat=? AND mid=?
                                      AND NOT own AND NOT handled AND notice='' AND kind!='recalled'""",
                                      (chat,mid)).rowcount:
                            wake = True
            if wake:
                self.wake.set()

    def refresh_thread(self, chat, thread, *, live=False):
        try:
            self.sync_thread(chat,thread,live=live)
        except Exception as exc:
            # Keep the original event and retry on the next background sweep.
            fs.log('thread_sync_error '+type(exc).__name__)

    def poll_threads(self, chat, before=0, after=''):
        """Discover new threads, including replies to old messages that became heads later."""
        if not self.cfg.get('history') or not (self.cfg.get('everyone') or chat in self.cfg.get('groups', [])):
            return 0, ''
        with self.db() as db:
            if not db.execute("SELECT 1 FROM rooms WHERE chat=? AND kind='group'",(chat,)).fetchone():
                return 0, ''
            known = {r[0] for r in db.execute(
                "SELECT DISTINCT thread_id FROM messages WHERE chat=? AND thread_id!=''",(chat,))}
            older = db.execute("""SELECT rowid,mid FROM messages WHERE chat=? AND thread_id=''
                AND mid GLOB 'om_*' AND kind!='recalled' AND (?=0 OR rowid<?)
                ORDER BY rowid DESC LIMIT 50""",(chat,before,before)).fetchall()
        fs.verify(self.cfg)
        recent = fs.get('im/v1/messages', container_id_type='chat', container_id=chat,
                        sort_type='ByCreateTimeDesc', page_size=50, user_id_type='open_id')
        heads = recent.get('items') or []
        missing = {r['mid'] for r in older} - {r['message_id'] for r in heads}
        if missing:
            try:
                batch = fs.get('im/v1/messages/mget', message_ids=sorted(missing), user_id_type='open_id')
                heads.extend(r for r in batch.get('items') or [] if r['message_id'] in missing)
            except (KeyError, ValueError, OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
                fs.log('thread_discovery_error '+type(exc).__name__)
        new = {r['thread_id'] for r in heads if r.get('chat_id')==chat and r.get('thread_id')} - known
        # Bound routine refreshes even when this group has hundreds of old topics.
        batch = sorted(t for t in known if t>after)[:4]
        for thread in sorted(new) + batch:
            self.refresh_thread(chat,thread,live=True)
        return (older[-1]['rowid'] if len(older)==50 else 0, batch[-1] if len(batch)==4 else '')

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
            if parent:
                head = db.execute("""SELECT stamp FROM messages WHERE mid=? AND chat=?
                                   AND thread_root=mid""",(parent,chat)).fetchone()
                if head:
                    return db.execute("SELECT count(*) FROM messages WHERE chat=? AND stamp>=?",
                                      (chat,head['stamp'])).fetchone()[0]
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
            threads = set()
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
                self._merge_context(db,m)
                if row.get('deleted') is True:
                    self.mark_recalled(db,chat,m['mid'])
                if room['kind']=='group' and row.get('thread_id'):
                    threads.add(row['thread_id'])
            if not parent:
                token = data['page_token'] if data.get('has_more') and not reached_limit else 'end'
                db.execute("UPDATE rooms SET cursor=? WHERE chat=?", (token,chat))

        for thread in threads:
            self.refresh_thread(chat,thread)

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
        chat, mid, pending = req['chat'], req.get('mid', ''), req.get('pending', '')
        if not isinstance(chat, str) or not fs.CHAT.fullmatch(chat):
            raise Feedback('会话不存在')
        with self.db() as db:
            room = db.execute('SELECT kind FROM rooms WHERE chat=?', (chat,)).fetchone()
        if not room or room['kind'] not in ('p2p', 'group'):
            raise Feedback('会话不存在')
        private = room['kind'] == 'p2p'
        # A direct send can acknowledge a request locally without quoting it in Feishu.
        if not isinstance(mid, str) or not isinstance(pending, str) or (mid and pending):
            raise Feedback('请重新选择本会话中的消息。')
        source = mid or pending
        m = self.target(chat, source) if source else None
        if m:
            if m['kind']=='recalled':
                raise Feedback('原消息已撤回，无需回复。')
            if m['own'] or (not m['notice'] and not private):
                raise Feedback('请先选择一条收到的私聊或 @ 消息。')
            if pending and (not fs.MID.fullmatch(pending) or not m['notice'] or m['handled']):
                raise Feedback('请重新选择本会话中的消息。')
        quote = mid if mid and not schedules.is_run(m) else ''
        destination = {} if quote else {'chat': chat}
        key = req['key']
        if not re.fullmatch('[a-zA-Z0-9-]{16,48}', key):
            raise Feedback('发送标识无效')
        kind = req['kind']
        with tempfile.TemporaryDirectory() as tmp:
            fs.verify(self.cfg)
            if source and fs.MID.fullmatch(source) and self.sync_recalls([(chat,source)],verified=True):
                raise Feedback('原消息已撤回，无需回复。')
            if kind == 'text':
                text = req['text'].strip()
                if not 0 < len(text) <= 4000:
                    raise Feedback('请输入 1 至 4000 个字符')
                wire = text if private else group_text(text, lambda: self._roster(chat), self.cfg['bot'])
                sent = fs.reply(quote, key, text=wire, **destination)
            elif kind in ('image','file'):
                text = clean_name(req['filename'])
                limit = IMAGE_LIMIT if kind == 'image' else FILE_LIMIT
                data = base64.b64decode(req['data'],validate=True)
                if not 0 < len(data) <= limit:
                    raise Feedback('图片最大 10 MB，附件最大 30 MB。')
                (Path(tmp)/text).write_bytes(data)
                sent = fs.reply(quote, key, filename=text, kind=kind, cwd=tmp, **destination)
            else:
                raise Feedback('不支持该消息类型')
            with self.db() as db:
                self.insert(db, dict(mid=sent,chat=chat,sender=self.cfg['bot'],author=self.cfg['name'],
                                     own=1,stamp=int(time.time()*1000),kind=kind,text=text,resource='',parent=mid))
                if quote and m['thread_id']:
                    root = m['thread_root'] or mid
                    db.execute('UPDATE messages SET thread_id=?,thread_root=?,parent=? WHERE chat=? AND mid=?',
                               (m['thread_id'],root,root,chat,sent))
                # Keep the original request pending if a later attachment fails.
                if source and not req.get('more'):
                    db.execute('UPDATE messages SET handled=1 WHERE mid=? AND chat=?', (source,chat))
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
            if path.stat().st_size > FILE_LIMIT:
                raise Feedback('附件超过本地 30 MB 限制，请在飞书中下载。')
            return dict(filename=filename, data=base64.b64encode(path.read_bytes()).decode())

    def _member_data(self, chat):
        data = fs.invoke(['im', '+chat-members-list', '--as', 'bot', '--chat-id', chat,
                          '--page-all', '--page-limit', '0', '--json'], timeout=45)['data']
        if data.get('chat_id') != chat:
            raise ValueError()
        return data

    def _roster(self, chat):
        data = self._member_data(chat)
        people = [(item.get('name') or '', key == 'bots', item.get('member_id') or '')
                  for key in ('users', 'bots') for item in data[key] or []]
        return people, bool(data.get('has_more') or data.get('truncations'))

    def members(self, chat):
        """Read a known group's roster on demand. Keep remote identities out of storage."""
        with self.db() as db:
            if not fs.CHAT.fullmatch(chat) or not db.execute(
                    "SELECT 1 FROM rooms WHERE chat=? AND kind='group'", (chat,)).fetchone():
                raise Feedback('会话不存在')
        try:
            fs.verify(self.cfg)
            people, partial = self._roster(chat)
            rows = [dict(name=name or uid[-8:], bot=bot) for name, bot, uid in people]
            return dict(items=rows, partial=partial, local=False)
        except (RuntimeError, OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError):
            # A participant in local history may no longer be a member.
            with self.db() as db:
                rows = db.execute("""SELECT author FROM messages WHERE chat=? AND own=0
                                     AND sender LIKE 'ou_%' GROUP BY sender ORDER BY MAX(stamp) DESC""", (chat,))
                return dict(items=[dict(name=r['author'], bot=False) for r in rows], partial=True, local=True)

    def action(self, r):
        op, chat = r['op'], r.get('chat', '')
        if op == 'state':
            return self.snapshot(chat, max(50, min(int(r.get('count',50)), 5000)))
        if op == 'history':
            return self.history(chat, r.get('parent',''))
        if op == 'members':
            return self.members(chat)
        if op == 'preview_clear':
            return self.preview_clear()
        if op == 'clear_history':
            return self.clear_history(r.get('token'))
        if op == 'schedule_list':
            with self.db() as db:
                return [dict(row) for row in db.execute(
                    'SELECT * FROM schedules ORDER BY next_at IS NULL,next_at,title,sid')]
        if op in ('schedule_save','schedule_delete'):
            try:
                with self.sending, self.control, self.db() as db:
                    result = schedules.change(db, r)
            except schedules.Invalid as exc:
                raise Feedback(str(exc)) from exc
            self.wake.set()
            return result
        if op == 'journal_list':
            return self.journal_list(r.get('done') is True)
        if op == 'journal_origin':
            return self.task_origin(r.get('task'))
        if op == 'journal_archive':
            return self.archive_tasks(r)
        if op == 'archive_list':
            return self.archives()
        if op == 'archive_detail':
            return self.archives(r.get('archive') or '')
        if op == 'journal_save':
            return self.save_task(r)
        if op == 'initial_rules':
            try:
                return sky.initial_rules()
            except (OSError, ValueError, sky.Blocked) as exc:
                raise Feedback('无法读取初始指令，请重新安装工作台。') from exc
        if op == 'rules':
            with self.control, self.db() as db:
                prefs = sky.preferences()
                draft = sky.recovery(prefs['revision'])
                if draft:
                    prefs['draft'] = draft
                prefs['evolution'] = self.evolution(db)
                body = prefs['evolution']['body']
                # Legacy documents may be over budget. Let the owner edit all three
                # drafts before approving the first injection of previously local data.
                prefs['migrating'] = bool(body.strip()) and sky.synced() and not sky.synced(body)
                return prefs
        if op == 'save_evolution':
            # A memory-only save must not change instructions or knowledge.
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
                returned = sky.sync(prefs['value'], prefs['memory'], prefs['revision'],
                                    current_evolution=old['body'], evolution=body, memory_only=True)
                db.execute('UPDATE evolution SET body=?, version=version+1 WHERE id=1', (body,))
            if returned is False:
                return dict(version=r['version']+1,returnPending=True)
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
                returned = sky.sync(r['value'], r['memory'], r['revision'],
                                    current_evolution=current['body'], evolution=body)
                fs.status.pop('initial_notice', None)
                sky.RULES.with_suffix('.draft.json').unlink(missing_ok=True)
                if draft is not None:
                    db.execute('UPDATE evolution SET body=?, version=version+1 WHERE id=1', (body,))
            return dict(returnPending=True) if returned is False else None
        if op == 'send':
            try:
                return self.send(r)
            except Feedback:
                raise
            except Exception as exc:
                # The sender may have withdrawn the original during the send itself.
                source = r.get('mid') or r.get('pending')
                if source and fs.MID.fullmatch(source) and self.sync_recalls([(chat,source)]):
                    raise Feedback('原消息已撤回，无需回复。') from exc
                raise Feedback('未确认发送成功，请核对飞书后重试。草稿已保留。') from exc
        if op == 'load_post':
            return self.load_post(chat, r['mid'])
        if op == 'download':
            return self.download(chat, r['mid'], r.get('ref'))
        raise Feedback('操作不可用')
