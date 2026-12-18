"""Check a local installation. Never send a message or print conversation data."""
import argparse
import json
import os
import secrets
import sqlite3
import subprocess
import time
from pathlib import Path

STATE = Path.home() / 'Library/Application Support/FeishuSkydive'
HINTS = {
    'closed': '打开 ChatGPT 中的 Skydive，切到文字输入。',
    'window': '展开 Skydive 的文字输入框。',
    'draft': '请本人处理 Skydive 的未发送草稿，不要代为清空。',
    'accessibility': '在 macOS 辅助功能中允许 FeishuSkydive。',
    'busy': 'Skydive 正在工作，待空闲后再验收。',
}


def issues(status, now):
    if not 0 <= now - status.get('updated', 0) <= 15:
        return ['状态文件缺失或过期，请执行 bash service.sh status 检查服务。']
    if status.get('setup'):
        return ['请在工作台完成飞书绑定。']
    errors = []
    if status.get('feishu') != 'listening':
        errors.append('飞书未监听，请执行 bash install.sh --check。')
    if not status.get('window'):
        errors.append('工作台未就绪，请查看本机 service.log。')
    if status.get('initializing'):
        errors.append('正在同步初始指令，请等待工作台核对。')
    elif not status.get('rules') or status.get('skydive') == 'rules':
        errors.append('在工作台「指令与记忆」中保存并同步。')
    sky = status.get('skydive')
    if sky != 'ready' and sky != 'rules':
        errors.append(HINTS.get(sky, '检查 Skydive 文字输入框及辅助功能权限。'))
    if status.get('rules_draft'):
        errors.append('当前同步记录对应旧版。请在工作台核对恢复的工作指令草稿，保存并同步。')
    if status.get('pending'):
        errors.append('有排队中的提醒，请等待工作台投递后再验收。')
    if status.get('uncertain'):
        errors.append('有未确认的提醒，先在工作台核对，避免重复投递。')
    return errors


def check_reply(db, owner, marker):
    # Correlate the reply with the owner's specific private message.
    row = db.execute("""SELECT m.mid,m.chat,m.notice FROM messages m
        JOIN rooms r ON r.chat=m.chat WHERE r.kind='p2p' AND m.own=0
        AND m.sender=? AND instr(m.text,?)>0 ORDER BY m.stamp DESC LIMIT 1""",
                     (owner, marker)).fetchone()
    if not row:
        return '工作台还没收到本次验收私聊，请核对应用所有者和机器人。'
    if row[2] != 'sent':
        return '已收件，提醒尚未确认。请检查 Skydive 输入框和同步状态。'
    replies = db.execute("""SELECT text FROM messages WHERE parent=? AND chat=?
                            AND own=1 AND kind='text'""", row[:2])
    if any(r[0].strip() == '42' for r in replies):
        return ''
    return '提醒已投递，还没查到原消息下的 42 回复。请检查 ToDo 和 Skydive 状态。'


def wait_for(probe, seconds):
    deadline = time.monotonic() + seconds
    while True:
        result = probe()
        if not result:
            return
        if time.monotonic() >= deadline:
            raise SystemExit(result)
        time.sleep(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group()
    options.add_argument('--setup', action='store_true', help='检查安装和绑定窗口')
    options.add_argument('--wait-reply', action='store_true', help='等待所有者私聊验收')
    args = parser.parse_args()
    label = subprocess.check_output(['bash', str(Path(__file__).resolve().parents[1]/'service.sh'), 'label'],
                                    text=True).strip()
    if subprocess.run(['launchctl', 'print', f'gui/{os.getuid()}/{label}'],
                      capture_output=True).returncode:
        raise SystemExit('未找到运行中的工作台。已安装时执行 bash service.sh start。')

    def read():
        try:
            return json.loads((STATE/'status.json').read_text())
        except (OSError, ValueError):
            return {}

    if args.setup:
        def installed():
            status = read()
            if not status.get('window') or not 0 <= time.time()-status.get('updated',0) <= 15:
                return '工作台未响应，请检查当前用户的图形会话和 service.log。'
            if status.get('setup'):
                print('INSTALLED_WAITING_FOR_FEISHU', status['setup'], '· 请在工作台完成绑定。')
            elif issues(status, time.time()):
                print('INSTALLED_PENDING', ' '.join(issues(status, time.time())))
            else:
                print('READY · 本机已就绪。真实私聊收发需另行验收。')
            if status.get('skydive') in HINTS:
                print(HINTS[status['skydive']])
        wait_for(installed, 45)
        return

    def probe():
        status = read()
        return '\n'.join(issues(status, time.time()))

    wait_for(probe, 60)
    print('本机就绪，飞书已监听，工作台与 Skydive 已就绪，指令已同步。', flush=True)
    if not args.wait_reply:
        return
    config = json.loads((STATE/'config.json').read_text())
    owner = config['owner']
    marker = '验收-' + secrets.token_hex(4)
    print(f"请应用所有者在 3 分钟内私聊「{config['name']}」，复制发送下一行。", flush=True)
    print(f'{marker}  23 加 19 等于多少？请引用本条消息回复，只写数字。', flush=True)
    db = sqlite3.connect((STATE/'messages.sqlite').as_uri()+'?mode=ro', uri=True)
    try:
        wait_for(lambda: check_reply(db, owner, marker), 180)
    finally:
        db.close()
    print('通过。工作台记录了这次私聊及飞书接口确认的原消息回复 42。')


if __name__ == '__main__':
    main()
