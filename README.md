<div align="center">
  <img src="docs/mark.svg" width="68" alt="">
  <h1>skydive_worker</h1>
  <p><strong>Give Skydive a desk.</strong></p>
  <p>An open-source Mac workspace for Skydive, with a shared inbox, a work queue, a log, and Self-Evolving Memory.</p>
  <p>Change the brief mid-task. Skydive can pick up the new request, resume unfinished work, and reply to each teammate where they asked.</p>
  <p><strong><a href="https://octer-ai.github.io/skydive_worker/?start=handoff&amp;lang=en">Try it in your browser →</a></strong><br>Two requests are open. One deadline has changed. Pick what to send in this scripted demo. No login or download.</p>
  <p><a href="README.zh-CN.md">简体中文</a> · <a href="#install">Install with Codex</a> · <a href="INSTALL.en.md">Setup guide</a> · <a href="docs/DEMO.md">Demo timeline</a> · <a href="LICENSE">MIT</a></p>
</div>

> [!TIP]
> **Recommended companion for a dedicated Mac · [Skydive Approve for Me](https://github.com/octer-ai/skydive-approve-for-me)**<br>
> Away from your desk? This optional Octer tool can click `Approve` or reply to Skydive’s floating prompts. Install it separately and choose either feature.<br>
> **It does not evaluate requests.** The default reply grants blanket consent to continue. Use it only where unattended approval is appropriate.

## How does one AI teammate keep up with everyone?

On the same Mac, Worker keeps track of incoming requests while Skydive operates the apps. Watch the task list on the right as one teammate changes the brief and the other waits for a reply.

https://github.com/user-attachments/assets/f85aa2fb-842d-4a0d-b394-9bc87edc9077

**30 seconds · English narration and captions** · [Download MP4](https://raw.githubusercontent.com/octer-ai/skydive_worker/demo/Skydive-Worker-Mac-30s-en.mp4) · [Full Mac recording · 2:47](docs/DEMO.md) · [Download the original in 2K](https://raw.githubusercontent.com/octer-ai/skydive_worker/demo/late-set-2k.mp4) · [Workbench screenshot](docs/workbench.en.png)

| In the short | What to look for |
| --- | --- |
| 00:03 | **Plan from chat.** Requests arrive through Feishu. Skydive keeps a separate to-do for each task and records progress. |
| 00:09 | **Change course without losing track.** One task changes while the other stays queued. Each teammate gets a reply in the original chat. |
| 00:19 | **Learn from the work.** Skydive writes a reusable check into Self-Evolving Memory so it can apply the lesson next time. |

<sub>Edited highlights from a guided Mac demo with simulated Feishu chats. The task indicators are annotations. Skydive switches between tasks on one desktop. The full recording shows the original sequence at normal speed.</sub>

**[Take Peter’s shift](docs/shift.md)** · Pick what to send and what to remember in three decisions, right here on GitHub. No setup.

**[Try the three-message test](docs/three-messages.md)** · Two chats start with 12 guests. One changes to 15. Does your agent change both? Copy the prompts and score it out of four.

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

At [01:47 in the full recording](docs/DEMO.md), Peter turns a last-minute change into a reusable video review checklist. The date changes from project to project, but the same checklist applies. Check the end card against the latest brief, replay the cuts and verify which file you’re sending. The workbench syncs that lesson to Skydive alongside your instructions.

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

## Memory and roadmap

The work log tracks open tasks separately from completed work. Instructions and the knowledge base are owner-managed. Self-Evolving Memory holds reusable lessons. The three sections allow 3,000, 2,900 and 4,000 UTF-8 bytes respectively. The remaining 100 bytes cover headings and line breaks. Use the [English instructions template](WORK_RULES.en.md) as a starting point.

- [x] Feishu messages, replies, attachments, the work log and Self-Evolving Memory
- [ ] Optional Octer cloud RSIaaS integration for recursive self-improvement
- [ ] Idle review of completed work to consolidate lessons
- [ ] WeChat and Slack channels

## Contribute

Writing about the project? [Download the media kit (ZIP, 43 MB)](https://codeload.github.com/octer-ai/skydive_worker/zip/refs/heads/media-kit) for English and Chinese clips in landscape and portrait, subtitles, screenshots and a short description. Unzip and open `index.html` to preview offline.

[Report a problem](https://github.com/octer-ai/skydive_worker/issues/new) with a fictional example. Please remove private messages, logs and credentials before sharing. If the project proved useful, consider giving it a star on GitHub.

Independent MIT-licensed project. Unaffiliated with OpenAI or Feishu.
