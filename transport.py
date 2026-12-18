"""Feishu bot identity, filtered event stream, and messaging via lark-cli."""
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

CONFIG = Path('config.json')
CLI = shutil.which('lark-cli') or str(Path.home()/'.local/bin/lark-cli')
status = {'feishu': 'starting', 'skydive': 'checking'}
MID = re.compile(r'om_[A-Za-z0-9_-]+')
THREAD = re.compile(r'omt_[A-Za-z0-9_-]+')
CHAT = re.compile(r'oc_[A-Za-z0-9_-]+')
USER = re.compile(r'ou_[A-Za-z0-9_-]+')


def log(message):
    print(datetime.datetime.now().isoformat(timespec='seconds'), message, file=sys.stderr, flush=True)


def invoke(args, stdin=None, cwd=None, timeout=30):
    proc = subprocess.run([CLI]+args, input=stdin, stdin=None if stdin is not None else subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=timeout, cwd=cwd)
    if proc.returncode:
        raise RuntimeError("CLI failed")
    result = json.loads(proc.stdout)
    if not result.get('ok', True):
        raise RuntimeError("Feishu rejected request")
    return result


def get(path, **params):
    return invoke(['api', 'GET', '/open-apis/'+path, '--as', 'bot',
                   '--params', json.dumps(params)])['data']


def thread_messages(chat, thread):
    """The chat history API returns the head only. Read the entire thread in order."""
    if not CHAT.fullmatch(chat) or not THREAD.fullmatch(thread):
        raise ValueError('invalid thread')
    params = dict(container_id_type='thread', container_id=thread, page_size=50,
                  sort_type='ByCreateTimeAsc', user_id_type='open_id')
    tokens, rows = set(), []
    while True:
        page = get('im/v1/messages', **params)
        for row in page.get('items') or []:
            if (row.get('chat_id') != chat or row.get('thread_id') != thread
                    or not MID.fullmatch(row.get('message_id') or '')):
                raise ValueError('wrong thread')
            rows.append(row)
        if not page.get('has_more'):
            return rows
        token = page.get('page_token')
        if not token or token in tokens:
            raise ValueError('invalid thread cursor')
        params['page_token'] = token
        tokens.add(token)


def recalled(targets):
    """Only an explicit deletion for the expected (chat, message) is authoritative."""
    params = dict(message_ids=[mid for _, mid in targets], user_id_type='open_id')
    data = invoke(['api', 'GET', '/open-apis/im/v1/messages/mget', '--as', 'bot',
                   '--params', json.dumps(params)], timeout=5)['data']
    return {(r.get('chat_id'),r.get('message_id')) for r in data.get('items') or []
            if r.get('deleted') is True}.intersection(targets)


def verify(cfg):
    if invoke(['auth', 'status', '--json'])['appId'] != cfg['app']:
        raise RuntimeError('飞书 CLI 当前应用和安装时绑定的应用不同')


def check_events(app):
    """Ask the CLI about the published event without starting a second listener."""
    if (app.get('callback_info') or {}).get('callback_type') not in (None, '', 'websocket'):
        raise RuntimeError('请在飞书「事件与回调」改用长连接接收事件，发布版本后再检查。')
    try:
        result = invoke(['event', 'consume', 'im.message.receive_v1', '--as', 'bot', '--dry-run'])
        decision = result['data']['decision']
        if (decision['status'] != 'ready' or result.get('dry_run') is not True
                or decision.get('event_key') != 'im.message.receive_v1'
                or decision.get('identity') != 'bot'):
            raise ValueError()
    except (RuntimeError, ValueError, TypeError, KeyError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError('收件预检未通过。检查长连接、im.message.receive_v1 事件及发布状态，'
                           '运行 lark-cli event consume im.message.receive_v1 --as bot --dry-run 查看原因。') from exc


def missing_scopes(scopes):
    template = json.loads(Path(__file__).with_name('feishu-scopes.json').read_text())
    missing = set(template['scopes']['tenant']) - scopes
    if 'im:message.p2p_msg' in scopes:
        missing.discard('im:message.p2p_msg:readonly')
    if scopes & {'im:chat:readonly', 'im:chat', 'im:chat.group_info:readonly'}:
        missing.discard('im:chat.members:read')
    return sorted(missing)


class OwnerMismatch(RuntimeError):
    pass


def bind(expected=None):
    try:
        auth = invoke(['auth', 'status', '--json'])
    except (RuntimeError, ValueError) as exc:
        raise RuntimeError('请运行 lark-cli config init 配置应用，再执行 lark-cli auth login。') from exc
    aid = auth.get('appId') or ''
    if not re.fullmatch('cli_[a-zA-Z0-9]+', aid):
        raise ValueError('请先运行 lark-cli config init 配置飞书应用。')
    if expected and expected != aid:
        raise RuntimeError('当前飞书应用已切换，请重新核对。')
    identity = (auth.get('identities') or {}).get('user') or {}
    if not identity.get('openId'):
        raise RuntimeError('请由应用所有者执行 lark-cli auth login。')
    try:
        app = get('application/v6/applications/'+aid, lang='zh_cn', user_id_type='open_id')['app']
    except (KeyError, RuntimeError) as exc:
        raise RuntimeError('无法读取飞书应用信息，请检查 application:application:self_manage、应用发布状态和网络。') from exc
    owner = app['owner']['owner_id']
    if not USER.fullmatch(owner) or owner != identity.get('openId'):
        raise OwnerMismatch('请使用应用所有者的飞书账号配置 CLI')
    scopes = {s['scope'] for s in app['scopes'] if 'tenant' in s.get('token_types', ['tenant'])}
    missing = missing_scopes(scopes)
    if missing:
        print('完整功能缺少以下应用权限，请批量导入 feishu-scopes.json。'
              ' Missing app scopes for full functionality. Batch import feishu-scopes.json.',
              ', '.join(missing), file=sys.stderr)
    if expected and 'im:message.p2p_msg:readonly' in missing:
        raise RuntimeError('请开通 im:message.p2p_msg:readonly 并发布应用版本。')
    if 'im:message:send_as_bot' not in scopes:
        raise RuntimeError('请开通 im:message:send_as_bot 权限并发布应用版本。')
    cfg = json.loads(CONFIG.read_text()) if CONFIG.exists() else dict(app=aid, owner=owner)
    if cfg['app'] != aid or cfg['owner'] != owner:
        raise RuntimeError('飞书应用或所有者与已有配置不一致，已保留原绑定。')
    check_events(app)
    try:
        info = get('bot/v3/info')
    except (KeyError, RuntimeError) as exc:
        raise RuntimeError('无法读取机器人信息，请检查机器人能力、application:bot.basic_info:read 和发布状态。') from exc
    cfg.update(bot=info['open_id'], cli=str(Path(CLI).absolute()),
               history='im:message.group_msg' in scopes)
    cfg['name'] = info['app_name']
    cfg.setdefault('groups', [])
    cfg.setdefault('users', [])
    if not USER.fullmatch(cfg['bot']):
        raise ValueError('无法核对机器人 ID')
    verify(cfg)
    tmp = CONFIG.with_suffix('.tmp')
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2))
    tmp.chmod(0o600)
    tmp.replace(CONFIG)
    return cfg


def is_request(d, cfg):
    """Classify an authorized event using Feishu's structured mention IDs."""
    return d['chat_type'] == 'p2p' or any(
        isinstance(m, dict) and m.get('id') == cfg['bot'] for m in d.get('mentions') or [])


def accept(d, cfg):
    """Allow inbox context without expanding who can assign work."""
    if not isinstance(d, dict) or d.get('type') != 'im.message.receive_v1':
        return False
    if d.get('sender_type') != 'user' or not USER.fullmatch(str(d.get('sender_id', ''))):
        return False
    if not MID.fullmatch(str(d.get('message_id', ''))) or not CHAT.fullmatch(str(d.get('chat_id', ''))):
        return False
    try:
        if not 0 < int(d['create_time']) <= (time.time()+60)*1000:
            return False
    except (KeyError, ValueError, TypeError):
        return False
    trusted = cfg.get('everyone') is True or d['sender_id'] == cfg['owner'] or d['sender_id'] in cfg.get('users', [])
    if d.get('chat_type') == 'p2p':
        return trusted
    if d.get('chat_type') != 'group' or not (trusted or d['chat_id'] in cfg.get('groups', [])):
        return False
    return is_request(d, cfg) or cfg.get('history') is True


def watch(cfg, receive):
    def diagnostics(proc):
        for line in proc.stderr:
            if '[event] ready' in line or 'websocket: connected' in line:
                status['feishu'] = 'listening'
            if 'disconnected' in line:
                status['feishu'] = 'reconnecting'

    while os.getppid() > 1:
        proc = None
        try:
            verify(cfg)
            proc = subprocess.Popen([CLI, 'event', 'consume', 'im.message.receive_v1', '--as', 'bot'],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            threading.Thread(target=diagnostics, args=(proc,), daemon=True).start()
            for line in proc.stdout:
                try:
                    d = json.loads(line)
                    if accept(d, cfg):
                        receive(d)
                except Exception as exc:
                    log('event_error '+type(exc).__name__)
        except Exception as exc:
            log('listener_error '+type(exc).__name__)
        finally:
            status['feishu'] = 'offline'
            if proc and proc.poll() is None:
                proc.terminate()
        time.sleep(5)


def reply(mid, key, text=None, filename=None, kind=None, cwd=None, *, chat=None):
    if chat is not None:
        if not CHAT.fullmatch(chat) or mid:
            raise ValueError('invalid chat destination')
        args = ['im', '+messages-send', '--as', 'bot', '--chat-id', chat]
    else:
        if not MID.fullmatch(mid):
            raise ValueError('invalid reply destination')
        args = ['im', '+messages-reply', '--as', 'bot', '--message-id', mid]
    args += ['--idempotency-key', key]
    if filename:
        args += ['--'+kind, './'+filename]
        body = None
    else:
        args += ['--msg-type', 'text', '--content', '-']
        body = json.dumps({'text': text}, ensure_ascii=False)
    result = invoke(args, body, cwd=cwd, timeout=100)
    sent = result['data']['message_id']
    if not MID.fullmatch(sent):
        raise RuntimeError('missing message id')
    return sent


if __name__ == '__main__':
    os.umask(0o077)
    try:
        print('绑定成功', bind()['name'])
    except (KeyError, TypeError, subprocess.TimeoutExpired, OSError, ValueError, RuntimeError) as exc:
        reason = str(exc) if isinstance(exc, (ValueError, RuntimeError)) else ''
        if not reason or reason in ('CLI failed', 'Feishu rejected request'):
            reason = '请检查网络、飞书应用信息读取权限和机器人能力，确认应用已发布并执行 lark-cli auth status。'
        sys.exit('飞书绑定失败。' + reason)
