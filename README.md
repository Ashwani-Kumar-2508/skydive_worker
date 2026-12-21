<div align="center">
  <img src="docs/mark.svg" width="68" alt="">
  <h1>skydive_worker</h1>
  <p><strong>Give Skydive a desk.</strong></p>
  <p>An open-source Mac workspace for Skydive, with a shared inbox, a work queue, a log, and Self-Evolving Memory.</p>
  <p>Change the brief mid-task. Skydive can pick up the new request, resume unfinished work, and reply to each teammate where they asked.</p>
  <p><a href="README.zh-CN.md">简体中文</a> · <a href="#install">Install with Codex</a> · <a href="INSTALL.en.md">Setup guide</a> · <a href="docs/DEMO.md">Demo timeline</a> · <a href="LICENSE">MIT</a></p>
</div>

## Two chats, one Mac, and a change of plan

Mia asks for a video edit. Ben needs a lunch quote. Then Mia changes the date. Can the worker finish both jobs without sending the wrong file?

https://github.com/user-attachments/assets/1747b48d-72d7-4c16-9e68-9cac5db12da8

**[Download the full-quality recording · 2K · 2:47 · 39.5 MB](https://raw.githubusercontent.com/octer-ai/skydive_worker/demo/late-set-2k.mp4)** · [Bilingual timeline](docs/DEMO.md) · [Workbench screenshot](docs/workbench.en.png)

| Time | What happens on the Mac |
| --- | --- |
| 00:38 | Ben asks for a lunch comparison after the edit. Skydive acknowledges him, adds a second to-do and returns to the edit. |
| 00:55 | Mia moves the event to September 19. Skydive replaces the old end card, plays the cut through and checks the date. |
| 01:47 | The digital employee learns from the edit and updates its own Self-Evolving Memory. |
| 02:08 | Mia gets one MP4 attached to her revised request. The old version never goes out. |
| 02:30 | After checking both quotes in Calculator, Skydive tells Ben which option saves $39.20 and leaves $30 in the budget. |

<sub>One continuous Mac recording. Two simulated chats and guided desktop tasks. Skydive performed the work in iMovie and Calculator. Replies and memory stayed in the demo environment. Local file details are masked.</sub>

## How a teammate picks up where they left off

[Skydive](https://learn.chatgpt.com/docs/features/skydive) can operate a Mac. Its desk puts chats on the left, the conversation in the middle and unfinished work on the right.

| On the desk | When a teammate changes the brief |
| --- | --- |
| **Chat** | A short alert brings Skydive back to the conversation. It can read earlier messages and quotes, ask a question or send files in reply. |
| **Work queue and log** | Each to-do records who asked, where the work stands and what comes next. The instructions call for a final reply even if a task fails or gets canceled. Once delivery is confirmed, the worker checks it off. |
| **Schedule** | Ask for a Monday report for the next six months. Skydive can schedule the work, change it later and report back to the chosen group or direct chat. |
| **Self-Evolving Memory** | Skydive can turn a lesson into a reusable check and revise it as it learns more. |

The queue keeps unfinished work visible. Skydive decides when to switch tasks. A follow-up can arrive too late to stop an action already in progress.

## Connect your team's chat channels

Your team stays in Feishu. Skydive sees the conversation, the task queue, and its work log in one workspace.

- **Feishu · Available now.** Direct messages and group @mentions can start a task. Mention the worker again for updates in a group. It decides whether to send text, images or files directly or quote the original request.
- **WeChat and Slack · Planned.** We want to bring conversations from more channels to the same desk.

You maintain the instructions and knowledge base. Skydive maintains its own memory. All three sync to Skydive and are shared across conversations. Keep credentials and personal data out of them.

## Learning a lesson, then improving the lesson

**Self-Evolving Memory · Available today**

At 01:47, Peter saves a lesson from Mia’s last-minute change. The date changes from project to project, but the same checklist applies. Check the end card against the latest brief, replay the cuts and verify which file you’re sending. The workbench syncs that lesson to Skydive alongside your instructions.

**Recursive self-improvement · Planned via Octer’s cloud RSIaaS**

What if the timeline looks right but the wrong file still goes out? We plan to let the worker use later results to test and revise its own advice. For instance, it could learn to open the exact MP4 it’s about to send and check the last frame. On future deliveries, it could track whether that extra check catches more mistakes.

The Octer integration will be optional. Self-Evolving Memory already works without an Octer account.

[Learn more about Octer RSI](https://octer.ai/rsi-lab)

## Install

You'll need macOS 26 or later, access to [Skydive in ChatGPT for Mac](https://learn.chatgpt.com/docs/features/skydive) and a Feishu account. Keep the Mac awake and unlocked. The worker uses the Feishu CLI, Swift, WebKit and SQLite. It runs without a public webhook, a separate model API key or an always-on Codex process.

Switch between English and Chinese at the top right of Worker Desk. Messages, drafts and memory keep their original text.

> [!WARNING]
> On first install, Worker Desk fills empty Skydive instructions with the [English](WORK_RULES.en.md) or [Chinese](WORK_RULES.md) template. Both grant broad permission to send messages and files, sign in and retain private data and credentials. Review the template before installing. You can edit it later. Under **Instructions & Memory → Instructions**, choose **View default instructions** to read and copy either language without changing your draft.

**With Codex** — paste this into Codex on the target Mac.

```text
Install skydive_worker on this Mac. Run the command below and preserve existing settings. I'll connect Feishu and grant permissions in the setup window. Report the installation status and pending steps. Only claim delivery after verification.
d=$(mktemp -d) && curl -fsSL --retry 3 https://raw.githubusercontent.com/octer-ai/skydive_worker/main/setup.sh -o "$d/setup.sh" && bash "$d/setup.sh"
```

Setup checks Command Line Tools, ChatGPT and the Feishu CLI. Sign in, open Skydive and approve Mac permissions. Create a bot by scanning a code or connect an existing app in the setup window. Repeat the prompt to reopen setup.

**By hand** — follow the [step-by-step installation guide](INSTALL.en.md). The final test asks you to send a unique private message, then checks for the reply to that specific message.

> [!IMPORTANT]
> A fresh install accepts tasks from the app owner only. Use a separate macOS account with access limited to the apps and data needed for the job. Everyone you authorize shares the same desktop, journal and Skydive session. Group requests need an explicit @mention each time.

## Optional companion · Skydive Approve for Me

If you assign a task in Feishu and step away from your Mac, Skydive may pause for confirmation. Our other open-source project, [Skydive Approve for Me](https://github.com/octer-ai/skydive-approve-for-me), can click `Approve` automatically or send a preset reply when a new Skydive floating label appears. Install it separately and enable either feature or both.

> **Use only where unattended approval is appropriate.** The tool does not evaluate requests. Its default reply gives Skydive blanket consent to continue.

## Memory and roadmap

The work log tracks open tasks separately from completed work. Instructions and the knowledge base are owner-managed. Self-Evolving Memory holds reusable lessons. The three sections allow 3,000, 2,900 and 4,000 UTF-8 bytes respectively. The remaining 100 bytes cover headings and line breaks. Use the [English instructions template](WORK_RULES.en.md) as a starting point.

- [x] Feishu messages, replies, attachments, the work log and Self-Evolving Memory
- [ ] Optional Octer cloud RSIaaS integration for recursive self-improvement
- [ ] Idle review of completed work to consolidate lessons
- [ ] WeChat and Slack channels

## Contribute

[Report a problem](https://github.com/octer-ai/skydive_worker/issues/new) with a fictional example. Please remove private messages, logs and credentials before sharing. If the project proved useful, consider giving it a star on GitHub.

Independent MIT-licensed project. Unaffiliated with OpenAI or Feishu.
