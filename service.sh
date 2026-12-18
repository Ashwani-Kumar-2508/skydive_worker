#!/bin/bash
set -eu
state="$HOME/Library/Application Support/FeishuSkydive"
# Preserve the bundle identity and Accessibility grant on existing Macs.
label=local.skydive.FeishuSkydive
info="$HOME/Applications/FeishuSkydive.app/Contents/Info.plist"
if [ -f "$info" ]; then
  existing=$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$info")
  if [[ "$existing" =~ ^local\.[a-zA-Z0-9_-]+\.FeishuSkydive$ ]]; then label="$existing"; fi
fi
domain="gui/$(id -u)"
case ${1:-status} in
  label) echo "$label" ;;
  status)
    if launchctl print "$domain/$label" >/dev/null 2>&1; then
      if [ ! -f "$state/status.json" ]; then echo "正在启动"; exit 0; fi
      cat "$state/status.json"
      echo
      [ -f "$state/config.json" ] || exit 0
      cli=$(/usr/bin/python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["cli"])' "$state/config.json")
      "$cli" event status
    else
      echo '已停止'
    fi
    ;;
  stop)
    launchctl bootout "$domain/$label" 2>/dev/null || true
    if [ -f "$state/pid" ]; then
      pid=$(cat "$state/pid")
      if ps -p "$pid" -o command= | grep -q '/FeishuSkydive.app/Contents/MacOS/FeishuSkydive'; then
        kill "$pid"
      fi
    fi
    launchctl disable "$domain/$label"
    ;;
  start)
    launchctl enable "$domain/$label"
    if ! launchctl print "$domain/$label" >/dev/null 2>&1; then
      launchctl bootstrap "$domain" "$HOME/Library/LaunchAgents/$label.plist"
    fi
    ;;
  *) echo 'bash service.sh [status|stop|start]'; exit 2;;
esac
