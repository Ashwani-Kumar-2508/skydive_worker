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


def bind():
    try:
        auth = invoke(['auth', 'status', '--json'])
    except (RuntimeError, ValueError) as exc:
        raise RuntimeError('请运行 lark-cli config init 配置应用，再执行 lark-cli auth login。') from exc
    aid = auth.get('appId') or ''
    if not re.fullmatch('cli_[a-zA-Z0-9]+', aid):
        raise ValueError('请先运行 lark-cli config init 配置飞书应用。')
    identity = (auth.get('identities') or {}).get('user') or {}
    if not identity.get('openId'):
        raise RuntimeError('请由应用所有者执行 lark-cli auth login。')
    try:
        app = get('application/v6/applications/'+aid, lang='zh_cn', user_id_type='open_id')['app']
    except (KeyError, RuntimeError) as exc:
        raise RuntimeError('无法读取飞书应用信息，请检查 application:application:self_manage、应用发布状态和网络。') from exc
    owner = app['owner']['owner_id']
    if not USER.fullmatch(owner) or owner != identity.get('openId'):
        raise RuntimeError('请使用应用所有者的飞书账号配置 CLI')
    scopes = {s['scope'] for s in app['scopes'] if 'tenant' in s.get('token_types', ['tenant'])}
    if 'im:message:send_as_bot' not in scopes:
        raise RuntimeError('请开通 im:message:send_as_bot 权限并发布应用版本。')
    cfg = json.loads(CONFIG.read_text()) if CONFIG.exists() else dict(app=aid, owner=owner)
    if cfg['app'] != aid or cfg['owner'] != owner:
        raise RuntimeError('飞书应用或所有者与已有配置不一致，已保留原绑定。')
    check_events(app)
    optional = {'im:message.group_at_msg:readonly', 'im:message:readonly', 'im:chat:read', 'im:resource'}
    if optional - scopes:
        print('请核对群聊、消息读取与附件权限，应用未列出', ', '.join(sorted(optional - scopes)), file=sys.stderr)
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
    CONFIG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2))
    CONFIG.chmod(0o600)
    print('绑定成功', info['app_name'])


def accept(d, cfg):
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
    return any(isinstance(m, dict) and m.get('id') == cfg['bot'] for m in d.get('mentions') or [])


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


def reply(mid, key, text=None, filename=None, kind=None, cwd=None):
    args = ['im', '+messages-reply', '--as', 'bot', '--message-id', mid, '--idempotency-key', key]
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
        bind()
    except (KeyError, TypeError, subprocess.TimeoutExpired, OSError, ValueError, RuntimeError) as exc:
        reason = str(exc) if isinstance(exc, (ValueError, RuntimeError)) else ''
        if not reason or reason in ('CLI failed', 'Feishu rejected request'):
            reason = '请检查网络、飞书应用信息读取权限和机器人能力，确认应用已发布并执行 lark-cli auth status。'
        sys.exit('飞书绑定失败。' + reason)
