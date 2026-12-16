<div align="center">
  <img src="docs/mark.svg" width="68" alt="">
  <h1>skydive_worker</h1>
  <p><strong>Give Skydive a team inbox and a memory on your Mac.</strong></p>
  <p>Request work in Feishu. Change the brief mid-task. Get the file back in the right chat.</p>
  <p><a href="README.md">简体中文</a> · <a href="#install">Install with Codex</a> · <a href="INSTALL.en.md">Setup guide</a> · <a href="docs/DEMO.md">Demo timeline</a> · <a href="LICENSE">MIT</a></p>
</div>

## Two interruptions in 55 seconds

Mia asks for a video edit. Ben needs a lunch quote. Then Mia changes the date. Can the worker finish both jobs without sending the wrong file?

[![The English workbench, Calculator and iMovie on one Mac. Open the 2K video.](docs/late-set.png)](https://raw.githubusercontent.com/octer-ai/skydive_worker/demo/late-set-2k.mp4)

**[Watch the full Mac recording · 2:47 · 2K](https://raw.githubusercontent.com/octer-ai/skydive_worker/demo/late-set-2k.mp4)** · [Bilingual timeline](docs/DEMO.md) · [Workbench screenshot](docs/workbench.en.png)

| Time | What happens on the Mac |
| --- | --- |
| 00:38 | Ben asks for a lunch comparison after the edit. Skydive acknowledges him, adds a second to-do and returns to the edit. |
| 00:55 | Mia moves the event to September 19. Skydive replaces the old end card, plays the cut through and checks the date. |
| 01:47 | The digital employee learns from the edit and updates its own Self-Evolving Memory. |
| 02:08 | Mia gets one MP4 attached to her revised request. The old version never goes out. |
| 02:30 | After checking both quotes in Calculator, Skydive tells Ben which option saves $39.20 and leaves $30 in the budget. |

<sub>One continuous Mac recording. Two simulated chats and guided desktop tasks. Skydive performed the work in iMovie and Calculator. Replies and memory stayed in the demo environment. Local file details are masked.</sub>

## Learning a lesson, then improving the lesson

**Self-Evolving Memory · Available today**

At 01:47, Peter saves a lesson from Mia’s last-minute change. The date changes from project to project, but the same checklist applies. Check the end card against the latest brief, replay the cuts and verify which file you’re sending. The workbench syncs that lesson to Skydive alongside your instructions.

**Recursive self-improvement · Planned via Octer’s cloud RSIaaS**

What if the timeline looks right but the wrong file still goes out? We plan to let the worker use later results to test and revise its own advice. For instance, it could learn to open the exact MP4 it’s about to send and check the last frame. On future deliveries, it could track whether that extra check catches more mistakes.

The Octer integration will be optional. Self-Evolving Memory already works without an Octer account.

## What happens when you change your mind?

A change of date is only useful if it arrives before the export. Each eligible Feishu message lands in the local inbox. The worker sends Skydive a short prompt to check that inbox, even while earlier work is underway.

Skydive can inspect the conversation, revise its to-do list and reply to the right message with text, screenshots or files. It decides when to switch tasks. A follow-up is **not a guaranteed stop**. An action may already have happened by the time Skydive sees the update.

You maintain the working instructions and knowledge base. Skydive can record reusable lessons in its own memory section. All three sections sync to the same Skydive session. Keep credentials and personal data out of them.

## Install

You'll need macOS 26 or later, access to [Skydive in ChatGPT for Mac](https://learn.chatgpt.com/docs/features/skydive) and a Feishu bot. Keep the Mac awake and unlocked. The worker uses the Feishu CLI, Swift, WebKit and SQLite. It runs without a public webhook, a separate model API key or an always-on Codex process.

Switch between English and Chinese at the top right of Worker Desk. Messages, drafts and memory keep their original text.

**With Codex** — paste this into Codex on the target Mac.

```text
Read https://raw.githubusercontent.com/octer-ai/skydive_worker/main/INSTALL.en.md
and follow it in order on this Mac. Explain the steps to me in English.
Check for existing installs and Feishu identity first. Preserve existing settings.
Pause for my sign-in, permission prompts and the test message, then continue.
Run scripts/verify.py --wait-reply and verify the bot replied 42 to that exact
message. Report the install path, checks and any remaining blockers.
```

**By hand** — follow the [step-by-step installation guide](INSTALL.en.md). The final test asks you to send a unique private message, then checks for the reply to that specific message.

> [!IMPORTANT]
> A fresh install accepts tasks from the app owner only. Use a separate macOS account with access limited to the apps and data needed for the job. Everyone you authorize shares the same desktop, journal and Skydive session. Group requests need an explicit @mention each time.

## Memory and roadmap

The work log tracks open tasks separately from completed work. Instructions and the knowledge base are owner-managed. Self-Evolving Memory holds reusable lessons. The three sections share a 10,000-byte UTF-8 budget, split into 3,000, 3,000 and 4,000 bytes respectively. Use the [English instructions template](WORK_RULES.en.md) as a starting point.

- [x] Feishu messages, replies, attachments, the work log and Self-Evolving Memory
- [ ] Optional Octer cloud RSIaaS integration for recursive self-improvement
- [ ] Idle review of completed work to consolidate lessons
- [ ] WeChat and Slack channels

## Contribute

[Report a problem](https://github.com/octer-ai/skydive_worker/issues/new) with a fictional example. Please remove private messages, logs and credentials before sharing. If the project proved useful, consider giving it a star on GitHub.

Independent MIT-licensed project. Unaffiliated with OpenAI or Feishu.
