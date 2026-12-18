#!/bin/bash
# Entry point for a fresh Mac. Can be downloaded and run on its own.
set -eu
umask 077
fail() { printf '%s\n' "$1" >&2; exit 1; }
[ "$(uname -s)" = Darwin ] && [ "$(id -u)" != 0 ] || fail "请用 Mac 的日常用户运行，不要用 sudo。"
version=$(sw_vers -productVersion)
[ "${version%%.*}" -ge 26 ] || fail "Skydive 需要 macOS 26 或更新版本。"
state="$HOME/Library/Application Support/FeishuSkydive"
bin="$HOME/.local/bin"
export PATH="$PATH:$bin"
root=$(cd "$(dirname "$0")" && pwd)
case "${1:-}" in ''|--check|--upgrade) ;; *) fail 'bash setup.sh [--check|--upgrade]' ;; esac

tools_ready() {
  xcode-select -p >/dev/null 2>&1 && xcrun --find swiftc >/dev/null 2>&1 &&
    /usr/bin/python3 -c 'import sqlite3,sys;sys.exit(sys.version_info < (3,9))' >/dev/null 2>&1
}
if ! tools_ready; then
  echo "WAIT_CLT · 请在系统窗口确认安装 Command Line Tools。"
  [ "${1:-}" != --check ] || exit 2
  xcode-select --install 2>/dev/null || true
  for i in {1..240}; do sleep 5; tools_ready && break; done
  tools_ready || fail "开发工具尚未就绪，请完成安装后重试。"
fi
# An unbound GUI consumes this request on its next heartbeat. Reopen it
# without downloading another checkout or disturbing an in-progress scan.
if [ -z "${1:-}" ] && [ -f "$state/setup-cli" ] && [ ! -f "$state/config.json" ] &&
   [ -x "$state/数字员工工作台" ] && [ -f "$state/status.json" ]; then
  touch "$state/show-setup"
  for i in {1..8}; do
    sleep 1
    [ -e "$state/show-setup" ] && continue
    if /usr/bin/python3 - "$state/status.json" <<'PYTHON'
import json, sys, time
with open(sys.argv[1]) as f:
    status = json.load(f)
if not (status.get('window') and status.get('setup') and 0 <= time.time()-status['updated'] <= 15):
    sys.exit(1)
print("INSTALLED_WAITING_FOR_FEISHU", status["setup"], "· 已重新打开工作台，请完成绑定。")
if status.get('skydive') == 'accessibility':
    print("请在 Mac 的辅助功能中允许 FeishuSkydive。")
PYTHON
    then
      exit 0
    fi
    break
  done
fi
if [ ! -f "$root/install.sh" ] || [ ! -f "$root/onboarding.py" ] || [ ! -f "$root/Bridge.swift" ]; then
  # Never pull into, clean or overwrite a user's old checkout or extracted ZIP.
  mkdir -p "$HOME/Developer"
  root=$(mktemp -d "$HOME/Developer/skydive-worker.XXXXXXXX")
  echo "SOURCE=$root"
  if ! GIT_TERMINAL_PROMPT=0 git -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=20 clone --depth=1 --single-branch --branch main https://github.com/octer-ai/skydive_worker.git "$root/source"; then
    echo 'Git 下载未完成，尝试官方源码压缩包。'
    curl --proto '=https' --proto-redir '=https' --retry 2 --connect-timeout 10 --max-time 150 -fsSL https://codeload.github.com/octer-ai/skydive_worker/tar.gz/refs/heads/main -o "$root/main.tar.gz"
    mkdir "$root/archive"
    tar -xzf "$root/main.tar.gz" --strip-components=1 -C "$root/archive"
    root="$root/archive"
  else
    root="$root/source"
  fi
fi
cd "$root"
echo "WORKER_SOURCE=$PWD"
bash scripts/install-chatgpt.sh "${1:-}"
label=$(bash service.sh label)
if [ "${1:-}" != --upgrade ] && [ -x "$state/数字员工工作台" ] &&
   { [ -f "$state/config.json" ] || [ -f "$state/setup-cli" ]; }; then
  if ! launchctl print "gui/$(id -u)/$label" >/dev/null 2>&1 && [ "${1:-}" != --check ]; then
    bash service.sh start
  fi
  if [ ! -f "$state/config.json" ] && [ "${1:-}" != --check ]; then
    touch "$state/show-setup"
  fi
  echo '已有工作台，保留配置和窗口。需要更新程序请用 bash setup.sh --upgrade。'
else
  if [ "${1:-}" = --check ]; then
    [ -x "$bin/lark-cli" ] || command -v lark-cli >/dev/null || fail "NEED_CLI · 运行 bash setup.sh 自动安装。"
    exec bash install.sh --check
  fi
  bash scripts/install-lark-cli.sh
  echo '正在编译并安装工作台。'
  bash install.sh --guided
fi
/usr/bin/python3 scripts/verify.py --setup
