# Install skydive_worker on a Mac

[中文](INSTALL.md) · [English overview](README.md)

## Guided install

Paste this into Codex on the target Mac. In a fresh checkout, run `bash setup.sh` directly.

```text
Install skydive_worker on this Mac. Run the command below and preserve existing settings. I'll connect Feishu and grant permissions in the setup window. Report the installation status and pending steps. Only claim delivery after verification.
d=$(mktemp -d) && curl -fsSL --retry 3 https://raw.githubusercontent.com/octer-ai/skydive_worker/main/setup.sh -o "$d/setup.sh" && bash "$d/setup.sh"
```

Setup checks Command Line Tools, ChatGPT and the Feishu CLI. Sign in, open Skydive and approve Mac permissions. Create a bot by scanning a code or connect an existing app in the setup window. Repeat the prompt to reopen setup.

The script uses a fresh directory. If ChatGPT is missing and Applications is writable, it downloads the desktop build with Skydive and verifies its signature and identity. It preserves old copies and waits for manual updates.

**INSTALLED_WAITING_FOR_FEISHU** means the window has responded. Approve as app owner and complete publishing as prompted. Automatic checks continue after Codex exits. **INSTALLED_PENDING** means checks remain. **READY** covers local checks. For delivery, run `/usr/bin/python3 scripts/verify.py --wait-reply` in the printed WORKER_SOURCE directory. Save drafts before an explicit `bash setup.sh --upgrade`.

On first sync, empty Skydive instructions receive a [default template](WORK_RULES.en.md) with broad authorization including sending, login and storing sensitive information. Review it before installing.

## Manual setup and delivery verification

Skip steps already completed by guided setup.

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

In the [Feishu developer console](https://open.feishu.cn/app), check the matching app ID and enable the bot capability. **Import all Worker Desk scopes at once.** Copy the entire [feishu-scopes.json](feishu-scopes.json) file or run this from the repository root.

```bash
pbcopy < feishu-scopes.json
```

Open **Permissions & Scopes → Batch Actions → Batch import/export scopes → Import**. Paste the JSON, select **Next, Review New Scopes**, review the tenant scopes and confirm. Existing grants stay in place. Skip the import if all scopes are already active. Check your data policy first. Full context stores authorized group messages on this Mac, including messages that do not mention the bot.

| Purpose | Scopes |
| --- | --- |
| App and bot info | `application:application:self_manage`, `application:bot.basic_info:read` |
| Private messages and replies | `im:message.p2p_msg:readonly`, `im:message:send_as_bot` |
| Message details and chat info | `im:message:readonly`, `im:chat:read` |
| Explicit group mentions | `im:message.group_at_msg:readonly` |
| Images and files | `im:resource` |
| Group members and bots | `im:chat.members:read` |
| Live group context and history | `im:message.group_msg` stores ordinary messages locally within the allowed scope. Only direct messages and explicit @mentions trigger tasks. |

Under Events & Callbacks, select a long connection and subscribe to `im.message.receive_v1`. Do not replace an existing webhook without the owner's agreement. If changes are pending, review them and publish a version that includes the owner in the availability range. Skip publishing if already effective. Wait for any required approval. Test privately before joining a group.

## 4. Check and install

**Review the [English](WORK_RULES.en.md) or [Chinese](WORK_RULES.md) instructions before installing.** Both grant broad permission to send messages and files, sign in and retain private data and credentials. Instructions and memory sync to Skydive and are shared across chats. To limit this scope, edit the relevant template before first installation. Keep credentials in macOS Passwords.

```bash
bash install.sh --check && bash install.sh
bash service.sh status
```

The preflight checks the app binding, bot, scopes and published event. It lists missing app scopes together. For full functionality, import the same file and repeat the check once approved. A successful private chat test alone does not check group access. Installation compiles and signs the app and starts a per-user login service. Never leave a second event consumer running.

Use the **English** or **中文** button at the top right of Worker Desk to switch instantly. Your choice persists across launches. A fresh install uses Chinese on a Chinese Mac and English otherwise, with a matching instructions template. To start in English on a Chinese Mac, run `bash install.sh --check && SKYDIVE_WORKER_LANG=en bash install.sh` instead of the first line above. Use `zh` to force Chinese. An explicit language overrides a saved preference, so omit it for upgrades. Upgrades keep the selected language, or default to Chinese for older versions with no saved preference. Switching the UI does not translate existing instructions, knowledge, chats or memory. The CLI, some diagnostics and the internal Skydive alert use Chinese. The English template explains that alert.

## 5. Authorize and sync

1. In **System Settings → Privacy & Security → Accessibility**, enable **FeishuSkydive**. If missing, click **+** and use ⌘⇧G to add `~/Applications/FeishuSkydive.app`. Re-add it after a signing change if necessary.
2. Keep ChatGPT open with the Skydive text input expanded and empty. On first install, Worker Desk automatically fills empty Skydive custom instructions in the selected language and verifies the saved text. Wait for the ready status. If Settings stays open, choose **Back to app**.
3. Automatic setup leaves different existing instructions and open drafts alone. If manual sync is needed, copy anything you want to keep into **Worker Desk → Instructions & Memory** and review all three sections. **Save and sync** replaces native Skydive instructions, including unsaved edits. Anyone using the unlocked desktop can do this.
4. Edit **Instructions** at any time. Choose **View default instructions**, select Chinese or English and click **Copy**. The viewer is read-only. Paste any text you want into the editor, then choose **Save and sync** to apply your edits.

## 6. Verify a real reply

```bash
/usr/bin/python3 scripts/verify.py --wait-reply
```

Allow 60 seconds for readiness. Keep the process running and immediately show the owner the generated line containing a unique test ID and the question. The owner has three minutes to send the entire line by private Feishu chat to the named bot. Do not send as the bot. Check the exact reply **42** under that message in Feishu and wait for the verifier to succeed. Report the checkout, bot name, service state, sync status and verification result. Report an unverified installation honestly.

Stuck on your first reply? [Ask for setup help](https://github.com/octer-ai/skydive_worker/issues/new?template=first-run.yml) using only the step and a short description. Issues are public. Keep chat text, logs, screenshots, credentials and test IDs private.

### Schedule work

Once a chat appears, open **Schedule → Add schedule**. Enter a title and prompt, then select a group or direct chat for the result. Use the Mac’s local time. Choose one run or a daily, weekly or monthly schedule with a start and an inclusive end. Select the weekday separately for weekly tasks. Click a title to edit or delete it. No additional service or permissions are needed.

Keep the Mac and Worker Desk running. At the scheduled time, Skydive receives the prompt and a reference number. It should reply on the matching local entry in the chosen chat. Blocked tasks can remain pending. Upgrades preserve your instructions.

For example, suppose a daily **Daily report** schedule posts to a project chat at 9 a.m. If yesterday’s report has no reply yet, what happens at 9 a.m. today depends on whether yesterday’s reminder was dispatched:

- **Still queued for Skydive:** If yesterday’s entry (such as `#A1B2C3D4 Daily report`) has not been sent to Skydive yet, today’s 9 a.m. tick advances the next scheduled run without inserting a duplicate, keeping a single **Pending** reminder for that schedule.
- **Dispatched without a reply:** Once yesterday’s `#A1B2C3D4` prompt has been sent to Skydive (or marked **Pending · Alert unconfirmed**), today’s 9 a.m. tick creates a new entry with a new reference number, such as `#E5F60718 Daily report`, because yesterday’s task may still be awaiting a result. Before repeating work, check the bound chat and **Work log → ToDo** in Worker Desk (plus recent replies in Feishu) for both `#A1B2C3D4` and `#E5F60718`, and click **Reply** on the matching entry once the result is ready.

**Weekly review** runs on Mondays at 4 a.m. local time. It keeps the summary and daily details in **Work log → Archived** on this Mac. ToDo items with no update for more than 72 hours are flagged. Skydive is instructed to ask the requester in the original conversation whether the work is still needed, even when there is nothing to archive. It should leave unanswered items open and avoid repeated reminders. Select **Reply without quote** or **Quote & reply** before adding a to-do to link the original message. Edit or delete the built-in schedule under **Schedule**.

### Recovery

- For binding failures check `lark-cli auth status`. For event failures check `lark-cli event consume im.message.receive_v1 --as bot --dry-run`, long connection mode and the published version. If the console needs a live connection, temporarily run `lark-cli event consume im.message.receive_v1 --as bot --timeout 2m >/dev/null` during configuration. Stop it before installing.
- For a missing window or stale status run `bash service.sh start` and `bash service.sh status`. Keep service logs private. Run `/usr/bin/python3 scripts/verify.py` to check readiness without a message.
- For missing replies, check the owner, original message, ToDo, Skydive input and any permission prompts. Resolve the issue and repeat step 6 with a fresh ID.
- Stop with `bash service.sh stop`. This stops message reception. Stop an already active task in Skydive itself. All authorized users share one desktop, one work log and one Skydive session.
