# Install skydive_worker on a Mac

[中文](INSTALL.md) · [English overview](README.md)

**Success means the bot replies 42 to the exact private message sent by the Feishu app owner.** A running app window alone does not verify delivery.

If you are Codex, perform each step on the target Mac. Skip completed steps after checking them. Pause for the owner to sign in, authorize macOS access, confirm a Feishu action or send the test message. Resume after confirmation. Keep passwords, app secrets, tokens and login links out of the chat and logs. Preserve existing installs, app bindings and access policies.

## 1. Check the Mac

Use the local graphical login as a regular user. Keep the Mac online, awake and unlocked. Use a separate macOS account limited to the work you intend to delegate. No sudo, public webhook or extra model key is required.

```bash
sw_vers -productVersion
uname -m
xcode-select -p
```

You need macOS 26 or later and access to [Skydive](https://learn.chatgpt.com/docs/features/skydive) in [ChatGPT for Mac](https://chatgpt.com/download/). Install ChatGPT in /Applications.

**Check access before installing tools.** Open ChatGPT on the Mac and look for **Skydive** next to your profile at the bottom of the sidebar. If the button is missing, check the active account and workspace, choose **Check for Updates** from the app menu, then quit and reopen ChatGPT. If it is still missing, check [plan, seat and region availability](https://help.openai.com/en/articles/20001745-using-skydive-on-your-mac). Continue once you can open Skydive on this Mac.

If developer tools are missing, run `xcode-select --install`, wait for the installer to finish and rerun the checks.

```bash
git --version
xcrun swiftc --version
/usr/bin/python3 -c 'import sqlite3, sys; print(sys.version)'
open -a ChatGPT
```

Open Skydive, allow the requested screen recording and computer control permissions, and expand its text input. Leave it empty. The owner should handle any existing draft.

## 2. Check out the source

Reuse an existing checkout after checking its remote and working tree. Preserve local edits. Update a clean main branch only with `git pull --ff-only`. For a fresh checkout use an empty destination.

```bash
mkdir -p "$HOME/Developer"
git clone --single-branch https://github.com/octer-ai/skydive_worker.git "$HOME/Developer/skydive_worker"
cd "$HOME/Developer/skydive_worker"
```

Run all remaining commands in that directory, including after starting a new shell.

```bash
/usr/bin/python3 -m unittest -q
bash service.sh status
```

“已停止” means stopped, which is normal before installation. For a running installation run `/usr/bin/python3 scripts/verify.py`. If healthy and no upgrade is needed, go to step 6. Before any reinstall have the user save drafts. Keep the private data under `~/Library/Application Support/FeishuSkydive/` intact and out of the repository.

## 3. Bind a Feishu bot

```bash
bash scripts/install-lark-cli.sh
export PATH="$PATH:$HOME/.local/bin"
lark-cli --version
lark-cli profile list
```

This reuses an existing CLI or installs a checksum-verified [official build](https://github.com/larksuite/cli/releases/tag/v1.0.100). Repeat the PATH export in new shells if needed. A first-time profile may be empty.

- **Existing configured bot** — check `lark-cli auth status` and verify the app and owner. Preserve existing grants. Stop if it belongs to another integration.
- **No app** — run `lark-cli config init --new --brand feishu`. Keep the process running until the owner completes the device authorization in Feishu.
- **Existing app without a CLI profile** — have the owner run `lark-cli config init` interactively and enter credentials only at the local prompt.

For a new profile, sign in as the app owner with `lark-cli auth login --scope auth:user.id:read`, then run `lark-cli auth status`. If publication is required first, retry after publishing. The CLI checks the owner's identity. The worker sends and receives as the bot.

In the [Feishu developer console](https://open.feishu.cn/app), check the matching app ID and enable the bot capability. Grant the following **app identity** permissions.

| Purpose | Scopes |
| --- | --- |
| App and bot info | `application:application:self_manage`, `application:bot.basic_info:read` |
| Private messages and replies | `im:message.p2p_msg:readonly`, `im:message:send_as_bot` |
| Message details and chat info | `im:message:readonly`, `im:chat:read` |
| Explicit group mentions | `im:message.group_at_msg:readonly` |
| Images and files | `im:resource` |
| Optional full group history | `im:message.group_msg` |

Under Events & Callbacks, select a long connection and subscribe to `im.message.receive_v1`. Do not replace an existing webhook without the owner's agreement. Publish a version that includes the owner in the availability range. Wait for any required approval. Test privately before joining a group.

## 4. Check and install

```bash
bash install.sh --check && bash install.sh
bash service.sh status
```

The preflight checks the app binding, bot, scopes and published event. Installation compiles and signs the app and starts a per-user login service. Never leave a second event consumer running.

Use the **English** or **中文** button at the top right of Worker Desk to switch instantly. Your choice persists across launches. A fresh install uses Chinese on a Chinese Mac and English otherwise, with a matching instructions template. To start in English on a Chinese Mac, run `bash install.sh --check && SKYDIVE_WORKER_LANG=en bash install.sh` instead of the first line above. Use `zh` to force Chinese. An explicit language overrides a saved preference, so omit it for upgrades. Upgrades keep the selected language, or default to Chinese for older versions with no saved preference. Switching the UI does not translate existing instructions, knowledge, chats or memory. The CLI, some diagnostics and the internal Skydive alert use Chinese. The English template explains that alert.

## 5. Authorize and sync

1. In **System Settings → Privacy & Security → Accessibility**, enable **FeishuSkydive**. If missing, click **+** and use ⌘⇧G to add `~/Applications/FeishuSkydive.app`. Re-add it after a signing change if necessary.
2. Keep ChatGPT open. Close any open editor for native Skydive instructions after saving your changes.
3. In **Worker Desk → Instructions & Memory**, review the three tabs. Choose **Save and sync** and have the owner authenticate in the macOS prompt. Wait until verification succeeds.
4. If native instructions differ, preserve them. Review and merge the text with the owner first. Ensure identical combined text before retrying. Never clear existing memory to bypass the conflict.

## 6. Verify a real reply

```bash
/usr/bin/python3 scripts/verify.py --wait-reply
```

Allow 20 seconds for readiness. Keep the process running and immediately show the owner the generated line containing a unique test ID and the question. The owner has three minutes to send the entire line by private Feishu chat to the named bot. Do not send as the bot. Check the exact reply **42** under that message in Feishu and wait for the verifier to succeed. Report the checkout, bot name, service state, sync status and verification result. Report an unverified installation honestly.

### Recovery

- For binding failures check `lark-cli auth status`. For event failures check `lark-cli event consume im.message.receive_v1 --as bot --dry-run`, long connection mode and the published version. If the console needs a live connection, temporarily run `lark-cli event consume im.message.receive_v1 --as bot --timeout 2m >/dev/null` during configuration. Stop it before installing.
- For a missing window or stale status run `bash service.sh start` and `bash service.sh status`. Keep service logs private. Run `/usr/bin/python3 scripts/verify.py` to check readiness without a message.
- For missing replies, check the owner, original message, ToDo, Skydive input and any permission prompts. Resolve the issue and repeat step 6 with a fresh ID.
- Stop with `bash service.sh stop`. This stops message reception. Stop an already active task in Skydive itself. All authorized users share one desktop, one work log and one Skydive session.
