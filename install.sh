#!/bin/bash
set -eu
umask 077
fail() { printf '%s\n' "$1" >&2; exit 1; }
case "${1:-}" in
  ''|--check|--guided) ;;
  *) fail '用法：bash install.sh [--check|--guided]' ;;
esac
[ "$(uname -s)" = Darwin ] || fail '工作台需要安装了 Skydive 的 Mac。'
if [ ! -d /Applications/ChatGPT.app/Contents/Resources/Skydive.app ] && [ ! -d "$HOME/.codex/skydive/Skydive.app" ]; then
  fail '未找到 Skydive。请将 ChatGPT 放在 /Applications，打开 Skydive 并完成首次授权。'
fi
xcode-select -p >/dev/null 2>&1 && command -v swiftc >/dev/null && [ -x /usr/bin/python3 ] ||
  fail '请运行 xcode-select --install 安装命令行工具，完成后再次运行安装脚本。'
command -v lark-cli >/dev/null || [ -x "$HOME/.local/bin/lark-cli" ] ||
  fail '请先运行 bash scripts/install-lark-cli.sh，再按 INSTALL.md 绑定飞书应用。'
cd "$(dirname "$0")"
appdir="$HOME/Applications/FeishuSkydive.app"
state="$HOME/Library/Application Support/FeishuSkydive"
build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT
install -m 600 onboarding.py setup.html bot.py sky.py transport.py workbench.py schedules.py desk.html desk.en.json feishu-scopes.json "$build/"
if [ -f "$state/config.json" ]; then
  cp "$state/config.json" "$build/"
fi
if [ "${1:-}" = --guided ] && [ ! -f "$state/config.json" ]; then
  if [ -f "$state/messages.sqlite" ]; then
    fail "检测到旧消息库但没有对应绑定。请先恢复原 config.json，避免串用其他应用。"
  fi
  cli=$(command -v lark-cli || printf '%s' "$HOME/.local/bin/lark-cli")
  /usr/bin/python3 -c 'import os,sys;print(os.path.abspath(sys.argv[1]))' "$cli" > "$build/setup-cli"
else
  (cd "$build" && /usr/bin/python3 transport.py)
fi
language=$(/usr/bin/python3 scripts/language.py "$state")
if [ "${1:-}" = --check ]; then
  echo "已找到 Skydive 和开发工具，飞书应用绑定及收件预检通过。未安装或重启服务。"
  exit 0
fi
if [ ! -e "$state/WORK_RULES.md" ] && [ ! -e "$state/.rules-initialized" ]; then
  echo "初始指令包含发送、登录等广泛授权，并允许记录隐私和凭证。请查看 WORK_RULES.md 和 WORK_RULES.en.md。"
  echo "Defaults authorize sending and sign-in and allow retention of private data and credentials. Review WORK_RULES.md and WORK_RULES.en.md."
fi
swiftc Desk.swift -o "$build/数字员工工作台"
swiftc SyncRules.swift -o "$build/SyncRules"
swiftc FocusSky.swift -o "$build/FocusSky"
label=$(bash service.sh label)
mkdir -p "$appdir/Contents/MacOS" "$state"
chmod 700 "$state"
/usr/bin/python3 -c 'import sky,sys; from pathlib import Path; sky.install_defaults(Path(sys.argv[1]),sys.argv[2])' "$state" "$language"
if [ ! -x "$appdir/Contents/MacOS/FeishuSkydive" ] || [ Bridge.swift -nt "$appdir/Contents/MacOS/FeishuSkydive" ] || [ ! -f "$appdir/Contents/Info.plist" ]; then
  if [ ! -x "$appdir/Contents/MacOS/FeishuSkydive" ] || [ Bridge.swift -nt "$appdir/Contents/MacOS/FeishuSkydive" ]; then
    swiftc Bridge.swift -o "$appdir/Contents/MacOS/FeishuSkydive"
  fi
  cat > "$appdir/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
<key>CFBundleIdentifier</key><string>$label</string>
<key>CFBundleExecutable</key><string>FeishuSkydive</string>
<key>CFBundleName</key><string>FeishuSkydive</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleVersion</key><string>1</string>
<key>LSUIElement</key><true/>
<key>NSAccessibilityUsageDescription</key><string>向 Skydive 发送新消息提醒，并同步工作指令、知识库和自进化记忆。</string>
</dict></plist>
PLIST
  codesign --force --sign - "$appdir"
fi
bash service.sh stop
printf %s "$language" > "$state/ui-language"
install -m 700 "$build/数字员工工作台" "$build/SyncRules" "$build/FocusSky" "$state/"
if [ -f "$build/setup-cli" ]; then
  install -m 600 "$build/setup-cli" "$state/"
else
  install -m 600 "$build/config.json" "$state/"
fi
install -m 600 "$build/"*.py "$build/setup.html" "$build/desk.html" "$build/desk.en.json" "$build/feishu-scopes.json" "$state/"
agent="$HOME/Library/LaunchAgents/$label.plist"
mkdir -p "$HOME/Library/LaunchAgents"
cat > "$agent" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
<key>Label</key><string>$label</string>
<key>ProgramArguments</key><array><string>/usr/bin/open</string><string>-g</string><string>-W</string><string>$appdir</string></array>
<key>RunAtLoad</key><true/>
<key>KeepAlive</key><true/>
<key>ThrottleInterval</key><integer>12</integer>
</dict></plist>
PLIST
launchctl bootout "gui/$(id -u)/$label" 2>/dev/null || true
bash service.sh start
if [ -f "$build/setup-cli" ]; then
  echo "已安装，请在数字员工工作台完成飞书连接和 Mac 授权。"
  exit 0
fi
echo "工作台已启动。首次安装请允许 FeishuSkydive 使用辅助功能，工作台会自动同步初始指令。已有原生指令时，请在「指令与记忆」中核对后保存并同步。"
echo "同步后执行 /usr/bin/python3 scripts/verify.py --wait-reply 验收，日常查看状态用 bash service.sh status"
