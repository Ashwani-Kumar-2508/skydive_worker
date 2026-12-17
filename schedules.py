"""Local wall-clock schedules. SQLite owns both the cursor and the delivery queue."""
import calendar
import re
import secrets
from datetime import datetime, timedelta

import transport as fs

REVIEW_ID = "weekly-review"
REVIEW_PROMPT = (
    '请你总结并归档过去一周的已完成工作。\n'
    '复盘时先检查 ToDo 中超过 3 天未更新的工作，即使没有已完成工作也要检查。'
    '逐条核对发起人、原会话和最新进展，优先点「查看原消息」。如果仍需确认，在原会话回复原消息询问同事是否还要继续跟进。'
    '仅在同事明确表示不再需要时勾选完成。需要继续的更新进度和下一步。'
    '已经询问但未获答复的保留在 ToDo，注明询问时间和等待回复，不要重复催问。'
    '找不到原消息或不能确认对象时保留待办并注明原因，不猜测收件人。'
)
SCHEMA = """
CREATE TABLE IF NOT EXISTS schedules(
    sid TEXT PRIMARY KEY, version INTEGER NOT NULL, title TEXT NOT NULL, prompt TEXT NOT NULL,
    chat TEXT REFERENCES rooms(chat), cadence TEXT NOT NULL, weekday INTEGER,
    start TEXT NOT NULL, end TEXT, next_at TEXT, last_at TEXT);
"""
MINUTE = timedelta(minutes=1)


class Invalid(Exception):
    """Validation message safe to show in the editor."""


def local_minute():
    return datetime.now().replace(second=0, microsecond=0)


def initialize(db):
    """Seed once on creation/upgrade. A deleted default must stay deleted."""
    columns = {r['name']: r for r in db.execute('PRAGMA table_info(schedules)')}
    if columns and not columns['chat']['notnull']:
        return
    # Only the local review can have no chat. Preserve existing user schedules.
    if columns:
        db.execute('ALTER TABLE schedules RENAME TO schedules_before_review')
    db.execute(SCHEMA)
    if columns:
        db.execute('INSERT INTO schedules SELECT * FROM schedules_before_review')
        db.execute('DROP TABLE schedules_before_review')
    db.execute('CREATE INDEX schedule_due ON schedules(next_at)')
    now = local_minute()
    monday = now.replace(hour=4,minute=0) + timedelta(days=(-now.weekday()) % 7)
    if monday < now:
        monday += timedelta(days=7)
    db.execute("""INSERT INTO schedules(sid,version,title,prompt,cadence,weekday,start,next_at)
                  VALUES(?,1,?,?,'weekly',0,?,?)""",
               (REVIEW_ID,'工作复盘和自进化',REVIEW_PROMPT,iso(monday),iso(monday)))


def parse(value):
    try:
        return datetime.strptime(value, '%Y-%m-%dT%H:%M')
    except (TypeError, ValueError):
        raise Invalid('请选择有效的日期和时间。') from None


def iso(dt):
    return dt.isoformat(timespec='minutes') if dt else None


def next_run(row, lower):
    """First occurrence at or after lower. Retain the original day after short months."""
    first = parse(row['start'])
    mode = row['cadence']
    if mode == 'once':
        return first if first >= lower else None
    end = parse(row['end']) if row['end'] else datetime.max
    lower = max(first, lower)
    if lower > end:
        return None
    run = datetime.combine(lower.date(), first.time())
    if mode == 'monthly':
        def in_month(year, month):
            return first.replace(year=year, month=month,
                                 day=min(first.day, calendar.monthrange(year, month)[1]))
        run = in_month(lower.year, lower.month)
        if run < lower:
            if (lower.year, lower.month) == (end.year, end.month):
                return None
            run = in_month(lower.year + (lower.month == 12), lower.month % 12 + 1)
    else:
        days = 0 if run >= lower else 1
        if mode == 'weekly':
            days += (row['weekday'] - run.weekday() - days) % 7
        if days > (end.date() - run.date()).days:
            return None
        run += timedelta(days=days)
    return run if run <= end else None


def validate(db, req, now):
    chat = req.get('chat')
    local = req.get('sid') == REVIEW_ID
    if local:
        chat = None
    elif (not isinstance(chat, str) or not fs.CHAT.fullmatch(chat) or not db.execute(
            "SELECT 1 FROM rooms WHERE chat=? AND kind IN ('p2p','group')", (chat,)).fetchone()):
        raise Invalid('请选择已有的群聊或私聊。')
    title, prompt = req.get('title'), req.get('prompt')
    if (not isinstance(title, str) or not isinstance(prompt, str)
            or not title.strip() or not prompt.strip() or re.search(r'[\x00-\x1f]', title)
            or '\x00' in prompt or len(title) > 120 or len(prompt) > 4000):
        raise Invalid('请填写标题和提示词，分别最多 120 和 4000 个字符。')
    mode = req.get('cadence')
    day = req.get('weekday') if mode == 'weekly' else None
    if mode not in ('once','daily','weekly','monthly') or (
            mode == 'weekly' and (type(day) is not int or not 0 <= day <= 6)):
        raise Invalid('请选择重复方式和星期。')
    start = parse(req.get('start'))
    end = None if mode == 'once' or (local and not req.get('end')) else parse(req.get('end'))
    if end and end < start:
        raise Invalid('结束时间不能早于开始时间。')
    row = dict(title=title.strip(), prompt=prompt.strip(), chat=chat, cadence=mode,
               weekday=day, start=iso(start), end=iso(end))
    row['next_at'] = iso(next_run(row, now))
    if not row['next_at']:
        raise Invalid('所选范围内没有可执行的时间，请调整日程。')
    return row


def change(db, req):
    db.execute('BEGIN IMMEDIATE')
    sid = req.get('sid')
    deleting = req['op'] == 'schedule_delete'
    now = local_minute()
    if sid is not None or deleting:
        old = db.execute('SELECT * FROM schedules WHERE sid=?', (sid,)).fetchone()
        if not old or old['version'] != req.get('version'):
            raise Invalid('日程已变更，请重新打开日程表。')
        # A submitted job keeps its original chat and local reply target.
        removed = db.execute("""DELETE FROM messages WHERE mid GLOB ? AND kind='schedule'
                      AND notice='pending' AND NOT handled""", ('sched-'+sid+'-*',)).rowcount
        if deleting:
            db.execute('DELETE FROM schedules WHERE sid=?', (sid,))
            return
        # Saving changes during the trigger minute must not submit the same job twice.
        if old['last_at'] == iso(now) and not removed:
            now += MINUTE
    data = validate(db, req, now)
    if sid is None:
        data['sid'] = secrets.token_hex(16)
        db.execute("""INSERT INTO schedules(sid,version,title,prompt,chat,cadence,weekday,start,end,next_at) VALUES
            (:sid,1,:title,:prompt,:chat,:cadence,:weekday,:start,:end,:next_at)""", data)
    else:
        data['sid'] = sid
        db.execute("""UPDATE schedules SET version=version+1, title=:title, prompt=:prompt,
            chat=:chat, cadence=:cadence, weekday=:weekday, start=:start, end=:end,
            next_at=:next_at WHERE sid=:sid""", data)
    return data['sid']


def enqueue(db):
    now = local_minute()
    key = iso(now)
    if not db.execute('SELECT 1 FROM schedules WHERE next_at<=?', (key,)).fetchone():
        return
    db.execute('BEGIN IMMEDIATE')
    due = db.execute('SELECT * FROM schedules WHERE next_at<=? ORDER BY next_at,sid', (key,)).fetchall()
    for row in due:
        # A long outage creates at most one outstanding reminder per schedule.
        following = next_run(row, now + MINUTE)
        db.execute('UPDATE schedules SET next_at=?,last_at=? WHERE sid=?',
                   (iso(following),key,row['sid']))
        if row['end'] and row['end'] < key:
            continue
        prefix = 'sched-' + row['sid'] + '-'
        if db.execute("""SELECT 1 FROM messages WHERE mid GLOB ? AND notice='pending'
                         AND NOT handled""", (prefix+'*',)).fetchone():
            continue
        tag = secrets.token_hex(4).upper()
        db.execute("""INSERT INTO messages
            (mid,chat,sender,author,own,stamp,kind,text,resource,parent,notice)
            VALUES(?,?,'schedule','日程',0,?,'schedule',?,?,'','pending')""",
            (prefix+tag, row['chat'], int(datetime.now().timestamp()*1000),
             '#'+tag+' '+row['title'], row['prompt']))


def is_run(message):
    return message['kind'] == 'schedule' and message['mid'].startswith('sched-')


def instruction(message):
    if message['chat'] is None:
        return (f"【工作台内部日程，复盘结果只保存在本机】\n{message['resource']}\n\n"
                "检查完 ToDo 后，如有已完成工作，打开数字员工工作台 → 工作日志 → 已完成，点击「总结归档」。"
                "核对右侧全部已完成的工作，在左侧填写总结，点击「总结并归档」，到「已归档」核实。"
                "本次复盘不发回执，禁止外发总结或归档明细。仅可在对应原会话询问上述待办，不提及其他工作。")
    tag = message['mid'].split('-')[-1]
    return (f"【日程 #{tag}】\n{message['resource']}\n\n"
            f"请在数字员工工作台找到日程 #{tag} 所在会话，核对编号和会话。"
            "成功、失败或取消都要点击该日程的「回复」，在绑定会话反馈结果并确认发送。")
