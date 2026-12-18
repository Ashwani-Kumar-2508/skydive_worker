#!/bin/bash
# The current desktop build bundles Skydive. Never replace an existing ChatGPT.
set -eu
umask 077
app=/Applications/ChatGPT.app
ready() {
  [ -d "$app/Contents/Resources/Skydive.app" ] || [ -d "$HOME/.codex/skydive/Skydive.app" ]
}
ready && exit 0
[ "${1:-}" != --check ] || { echo 'WAIT_CHATGPT'; exit 2; }
download() (
  set -eu
  tmp=$(mktemp -d)
  stage=''
  cleanup() {
    if [ -d "$tmp/volume/ChatGPT.app" ]; then
      hdiutil detach "$tmp/volume" >/dev/null || return
    fi
    rm -f "$tmp/ChatGPT.dmg"
    rmdir "$tmp/volume" "$tmp" 2>/dev/null || true
    if [ -n "$stage" ]; then rm -rf "$stage"; fi
  }
  trap cleanup EXIT
  echo '正在下载包含 Skydive 的 ChatGPT 桌面端…'
  curl --proto '=https' --proto-redir '=https' -fsSL --retry 2 --connect-timeout 15 --max-time 900 \
    https://persistent.oaistatic.com/codex-app-prod/ChatGPT.dmg -o "$tmp/ChatGPT.dmg"
  mkdir "$tmp/volume"
  hdiutil attach -readonly -nobrowse -mountpoint "$tmp/volume" "$tmp/ChatGPT.dmg" </dev/null >/dev/null
  source="$tmp/volume/ChatGPT.app"
  test -d "$source/Contents/Resources/Skydive.app"
  check() {
    codesign --verify --strict -R='anchor apple generic and identifier "com.openai.codex" and certificate leaf[subject.OU] = "2DC432GLL2"' "$1"
  }
  check "$source"
  stage=$(mktemp -d /Applications/.worker-download.XXXXXXXX)
  ditto "$source" "$stage/ChatGPT.app"
  check "$stage/ChatGPT.app"
  [ ! -e "$app" ] && [ ! -L "$app" ] || exit 1
  mv -n "$stage/ChatGPT.app" "$app"
)
if [ ! -e "$app" ] && [ ! -L "$app" ] && [ -w /Applications ]; then
  # Keep errexit inside the download subshell, including signature verification.
  set +e
  download
  result=$?
  set -e
  if [ "$result" = 0 ] && ready; then
    echo '请登录 ChatGPT 并打开 Skydive。'
    open "$app" || true
    exit 0
  fi
fi
echo 'WAIT_CHATGPT · 请安装或更新 ChatGPT 到 /Applications，登录并打开 Skydive。检测到后自动继续。'
open https://chatgpt.com/download/ || true
for i in {1..240}; do sleep 5; ready && exit 0; done
echo '尚未找到 Skydive。完成后可重新运行安装提示词。' >&2
exit 1
