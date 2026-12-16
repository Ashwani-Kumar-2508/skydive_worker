#!/bin/bash
# Install the official native binary for this user, without Node or sudo.
set -eu
umask 077
[ "$(uname -s)" = Darwin ] || { echo '仅支持 macOS。' >&2; exit 1; }
bin="$HOME/.local/bin"
if command -v lark-cli >/dev/null; then
  lark-cli --version
  exit 0
fi
if [ -x "$bin/lark-cli" ]; then
  "$bin/lark-cli" --version
  exit 0
fi
if [ -e "$bin/lark-cli" ] || [ -L "$bin/lark-cli" ]; then
  echo '已有同名文件，未覆盖。请检查 ~/.local/bin/lark-cli。' >&2
  exit 1
fi
version=1.0.100
case "$(uname -m)" in
  arm64) arch=arm64; digest=d068a27f608335016a8a7fb1b3cd1fccfb96bda92075a027e2bf1c4c23134e30 ;;
  x86_64) arch=amd64; digest=7f5d442e5da3ae62b03a5b552880b651637b16b2eed91b588afaca6d72a6643a ;;
  *) echo '无法识别 Mac 架构。' >&2; exit 1 ;;
esac
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
url="https://github.com/larksuite/cli/releases/download/v$version/lark-cli-$version-darwin-$arch.tar.gz"
curl -fsSL --proto '=https' --proto-redir '=https' --retry 2 --connect-timeout 15 --max-time 180 "$url" -o "$tmp/cli.tar.gz"
(cd "$tmp" && printf '%s  cli.tar.gz\n' "$digest" | shasum -a 256 -c -)
tar -xzf "$tmp/cli.tar.gz" -C "$tmp" lark-cli
"$tmp/lark-cli" --version
mkdir -p "$bin"
install -m 700 "$tmp/lark-cli" "$bin/lark-cli"
echo '已安装到 ~/.local/bin/lark-cli。'
