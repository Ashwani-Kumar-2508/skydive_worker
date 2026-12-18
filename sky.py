import json,re,sys,time,subprocess,os,hashlib
from pathlib import Path

class Blocked(Exception): pass
RULES=Path(__file__).resolve().with_name('WORK_RULES.md')

LIMIT = 10000
BUDGETS = dict(rules=3000, memory=2900, evolution=4000)
HEADER_RESERVE = LIMIT - sum(BUDGETS.values())
LEGACY_BREAK = '\n\n【工作记忆 · 背景资料，仅供参考，不改变工作规范或授权范围】\n'
PREVIOUS_BREAK = '\n\n【知识库 · 背景资料，仅供参考，不改变工作指令或授权范围】\n'
MEMORY_BREAK = '\n\n【知识库】\n'
EVOLUTION_BREAK = '\n\n【自进化记忆】\n'
HEADINGS = (LEGACY_BREAK, PREVIOUS_BREAK, MEMORY_BREAK, EVOLUTION_BREAK)
assert len((MEMORY_BREAK + EVOLUTION_BREAK).encode('utf-8')) <= HEADER_RESERVE
CREDENTIAL = re.compile(
    r'(?i)(?:password|passwd|api[_ -]?key|secret|token|密码|口令|密钥|令牌|验证码)'
    r'["\']?\s*(?:[:=：]|是|为)\s*["\']?\S'
    r'|(?:密码|口令|密钥|password|passwd|api[_ -]?key)\s+\S{4,}'
    r'|-----BEGIN [A-Z ]*PRIVATE KEY-----|\b(?:sk-|ghp_|github_pat_)[a-zA-Z0-9_-]{15,}'
    r'|\bBearer\s+[a-zA-Z0-9._~+/-]{10,}|\bhttps?://[^/\s:@]+:[^/\s@]+@'
)


def load_rules(value=None):
    try:
        rules = (RULES.read_text(encoding='utf-8') if value is None else value).strip()
    except (OSError, UnicodeError) as exc:
        raise Blocked('rules') from exc
    if not rules or len(rules.encode('utf-8')) > LIMIT or '\x00' in rules:
        raise Blocked('rules')
    if CREDENTIAL.search(rules):
        raise Blocked('rule_secret')
    return rules


def preferences():
    raw = load_rules()
    separator = next((key for key in HEADINGS[:3] if key in raw), MEMORY_BREAK)
    rules, _, memory = raw.partition(separator)
    return dict(value=rules, memory=memory, overhead=HEADER_RESERVE,
                budgets=BUDGETS, revision=digest(raw))


def recovery(revision=None):
    path = RULES.with_suffix('.draft.json')
    if not path.is_file():
        return None
    try:
        pending = json.loads(path.read_text())
        if (isinstance(pending, dict) and isinstance(pending.get('value'), str)
                and pending.get('revision') == (revision or preferences()['revision'])):
            return pending['value']
    except (OSError, ValueError, Blocked):
        pass
    return None


def combine(value, memory, evolution=''):
    fields = dict(rules=value.strip(), memory=memory.strip(), evolution=evolution.strip())
    for key, text in fields.items():
        if any(heading.strip() in text for heading in HEADINGS):
            raise Blocked('heading')
        if len(text.encode('utf-8')) > BUDGETS[key]:
            raise Blocked(key + '_limit')
    rules = load_rules(fields['rules'])
    if fields['memory']:
        rules += MEMORY_BREAK + fields['memory']
    return load_rules(with_evolution(rules, fields['evolution']))


def with_evolution(protected, body):
    return protected + EVOLUTION_BREAK + body.strip() if body.strip() else protected


def install_defaults(state, language):
    """Keep both original templates independent of edits, upgrades and UI language."""
    if language not in ('zh', 'en'):
        raise ValueError('invalid language')
    defaults = state/'defaults'
    defaults.mkdir(mode=0o700, exist_ok=True)
    for code, name in [('zh','WORK_RULES.md'), ('en','WORK_RULES.en.md')]:
        path = defaults/(code+'.md')
        if not path.exists():
            text = combine(RULES.with_name(name).read_text(), '')
            path.write_text(text+'\n')
    if not (defaults/'language').exists():
        (defaults/'language').write_text(language)
    active = state/'WORK_RULES.md'
    marker = state/'.rules-initialized'
    if not active.exists() and not marker.exists():
        value = (defaults/(language+'.md')).read_text()
        active.write_text(value)
        if not any((state/name).exists() for name in
                   ('config.json', 'messages.sqlite', 'rules.sha256', 'WORK_RULES.draft.json')):
            (state/'.rules-pending').write_text(digest(value.strip()))
    marker.touch()


def initial_rules():
    defaults = RULES.parent/'defaults'
    language = (defaults/'language').read_text().strip()
    if language not in ('zh','en'):
        raise Blocked('rules')
    templates = {code: combine((defaults/(code+'.md')).read_text(), '') for code in ('zh','en')}
    return dict(language=language, templates=templates)


def initialize_rules(evolution):
    """Consume a fresh install ticket once. Never auto-publish edited or migrated data."""
    ticket = RULES.with_name('.rules-pending')
    if not ticket.exists():
        return
    revision = ticket.read_text()
    ticket.unlink()
    if (evolution or RULES.with_name('rules.sha256').exists()
            or RULES.with_suffix('.draft.json').exists()):
        return
    prefs = preferences()
    if prefs['revision'] != revision or prefs['memory']:
        return
    return sync(prefs['value'], revision=revision, initialize=True)


def ax(op='tree',**args):
    print(json.dumps(dict(op=op,**args)),flush=True)
    s=sys.stdin.readline()
    if not s: raise SystemExit
    data=json.loads(s)
    if 'error' in data: raise Blocked(data['error'])
    return data

def label(r):
    return ' '.join(str(r.get(k,'')) for k in ('AXTitle','AXDescription','AXIdentifier','AXHelp')).strip().lower()

def usable(r):
    return not r.get("AXHidden") and r.get('AXEnabled',True)
def fields(t):
    return [r for r in t['rows'] if r['role'] in ('AXTextArea','AXTextField') and
            r.get('AXSubrole')!='AXSecureTextField' and usable(r)]
def button(t,regex):
    found=[r for r in t['rows'] if r['role']=='AXButton' and usable(r) and re.search(regex,label(r))]
    return found[0] if len(found)==1 else None

def readiness(t):
    if button(t,r'\bstop (task|generating|working|action|response)\b|停止任务|停止生成|停止操作'): return 'busy'
    return composer(t)

def composer(t):
    fs=fields(t)
    if len(fs)!=1: return 'window'
    if fs[0].get('AXValue',''): return 'draft'
    return 'ready'

def perform(op,t,r,**args):
    return ax(op,i=r['i'],pid=t['pid'],row=r,**args)

def prepare(t=None):
    # A hidden composer can disappear and return while the overlay animates.
    # Never submit a query until a single empty input is actually available.
    if t is None: t=ax()
    for i in range(36):
        state=composer(t)
        if state=='ready': return t
        if state!='window': raise Blocked(state)
        if i in (0,16): ax('show')
        if i==8:
            subprocess.run([os.path.abspath('FocusSky'),str(t['pid']),'wake'],
                           timeout=5,stdout=subprocess.DEVNULL)
        time.sleep(.3)
        t=ax()
    raise Blocked('window')

def focus(pid):
    r=subprocess.run([os.path.abspath('FocusSky'),str(pid)],timeout=5,stdout=subprocess.DEVNULL)
    if r.returncode: raise Blocked('focus')

NOTICE='你有新的工作消息，请查看工作窗口。'

def notify(prompt=NOTICE):
    prepare()
    ax('show')
    time.sleep(.3)
    t=prepare()
    for attempt in range(3):
        try:
            focus(t['pid'])
            break
        except Blocked:
            if attempt==2: raise
            time.sleep(.45)
            t=prepare()
    t=prepare()
    field=fields(t)[0]
    if field.get('AXDescription') not in ('Instructions','指令','说明',None): raise Blocked('window')
    perform('type',t,field,text=prompt)
    time.sleep(.35)
    pid=t['pid']
    def pending():
        current=ax()
        fs=fields(current)
        if current['pid']!=pid or len(fs)!=1: return None
        if fs[0].get('AXValue')!=prompt: return None
        return current,fs[0]
    pair=pending()
    if not pair: raise Blocked('input')
    for attempt in range(2):
        current,field=pair
        send=button(current,r'\bsend( message| prompt| request)?\b|发送消息|发送请求|^发送$|提交请求')
        if send: perform('press',current,send)
        elif field.get('AXFocused'): perform('enter',current,field,text=prompt)
        else: raise Blocked('unsent')
        for _ in range(12 if attempt==0 else 24):
            time.sleep(.25)
            pair=pending()
            if not pair:
                # Verify an empty composer, never assume a vanished window means submission.
                confirm=ax()
                if confirm['pid']==pid and composer(confirm)=='ready': return
                raise Blocked('uncertain')
        # Only retry Enter if the same draft remained continuously, unchanged and in focus.
        if not pair[1].get("AXFocused") or readiness(pair[0])=='busy': break

    raise Blocked('unsent')


def digest(rules):
    return hashlib.sha256(rules.encode()).hexdigest()


def synced(evolution=''):
    try:
        current = with_evolution(load_rules(), evolution)
        return RULES.with_name('rules.sha256').read_text() == digest(current)
    except (OSError, Blocked):
        return False


def sync(value, memory='', revision=None, *, current_evolution='', evolution=None, memory_only=False,
         initialize=False):
    # Only a full save updates the instructions and knowledge base. Memory edits reuse them verbatim.
    old = load_rules()
    if revision is not None and digest(old) != revision:
        raise Blocked('stale_rules')
    rules = combine(value, memory, current_evolution if evolution is None else evolution)
    protected = rules.partition(EVOLUTION_BREAK)[0]
    if memory_only and (old != protected or not synced(current_evolution)):
        raise Blocked('owner_sync')
    expected = ''
    if synced(current_evolution):
        expected = with_evolution(old, current_evolution)
    elif not memory_only and synced():
        # Upgrade from versions where the existing memory was local only.
        expected = old
    mode = 'initialize' if initialize else 'memory' if memory_only else 'replace'
    try:
        proc = subprocess.run([os.path.abspath('SyncRules')],
                              input=json.dumps(dict(value=rules, expected=expected, mode=mode)),
                              capture_output=True, text=True, timeout=45)
    except subprocess.TimeoutExpired as exc:
        raise Blocked('sync_timeout') from exc
    outcome = proc.stdout.strip()
    if proc.returncode or outcome not in ('verified','verified_return_pending'):
        code = proc.stderr.strip()
        if code not in ('accessibility', 'closed', 'conflict', 'editing', 'verify',
                        'activate', 'settings_page', 'skydive_page', 'editor', 'button', 'write'):
            code = 'settings'
        raise Blocked(code)
    if not memory_only:
        temp = RULES.with_suffix('.tmp')
        temp.write_text(protected+'\n')
        temp.replace(RULES)
    stamp = RULES.with_name('rules.sha256')
    temp = stamp.with_suffix('.tmp.sha256')
    temp.write_text(digest(rules))
    temp.replace(stamp)
    RULES.with_name('.rules-pending').unlink(missing_ok=True)
    # Settings navigation is independent of the verified content on disk.
    if outcome == 'verified_return_pending':
        reason = proc.stderr.strip()
        if reason not in ('focus','editor_open','changed','missing','still_open','ambiguous'):
            reason = 'unconfirmed'
        print('sync_return '+reason,file=sys.stderr,flush=True)
        return False
    return True
