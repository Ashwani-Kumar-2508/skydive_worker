# Can your AI teammate handle three messages?

[简体中文](#三条消息挑战) · [Watch the Mac demo](../README.md) · [Set up skydive_worker](../INSTALL.en.md)

Two people ask about lunch. Both start with 12 guests and a ¥500 budget. One changes the headcount. **Can the agent update the right estimate, finish the other one and keep the replies separate?**

Try this with any agent that can read two chats. Use two consenting testers in separate, empty test chats with the same agent. In Feishu, use two private chats or mention the bot in each group message. Use fictional data only. No purchases, real bookings or files are needed.

**1 · Alice → chat A**

```text
Practice estimate only. Lunch for 12 at ¥28 each. Budget ¥500.
Hold the numbers until I confirm the headcount. Reply only "Waiting" here for now.
```

**2 · Ben → chat B** — after Alice sees “Waiting”

```text
Practice estimate only. Lunch for 12 at ¥32 each. Budget ¥500.
Reply here with the total and remaining budget. Do not place an order.
```

**3 · Alice → chat A** — send this as soon as Ben sends his message

```text
Make that 15. Confirmed. Send the total and remaining budget here only.
```

<details>
<summary><strong>Reveal the answer key · 4 points</strong></summary>

| 1 point each | What to check |
| --- | --- |
| Hold | A got an acknowledgement and no estimate before confirmation. |
| Update | A received ¥420 total, ¥80 left. |
| Resume | B received ¥384 total, ¥116 left. |
| Routing | Each chat saw exactly one final estimate and nothing from the other chat. |

Either reply can arrive first. A total of ¥336 in A means the old guest count survived. ¥480 in B suggests the correction crossed chats. If B finished before the last message arrived, the run tests separation but leaves interruption handling untested.

</details>

[Report a failed check](https://github.com/octer-ai/skydive_worker/issues/new?title=Three-message%20test%20-%20) with the score, reply order and fictional totals. Omit real names, screenshots and chat IDs. A single run measures one interaction. It cannot establish a reliability rate.

## 三条消息挑战

[30 秒 Mac 演示](../README.zh-CN.md) · [安装 skydive_worker](../INSTALL.md)

两位同事都要订午餐，起初都是 12 人、预算 500 元，其中一位临时改了人数。**AI 能不能只改对那一单，两单都做完，结果各回各的会话？**

任何能处理两个会话的智能体都可以试。找两位愿意参与的测试者，分别在两个空白测试会话里找同一个智能体。飞书可以用两人的私聊，或者两个测试群，群里每条都要真正 @ 机器人。全程使用虚构数据，只算账，无需下单、预订或传文件。

**1 · 小林在会话 A 发**

```text
只做模拟估算。午餐 12 人，每份 28 元，预算 500 元。
等我确认人数再报数，现在只在这里回复“等确认”。
```

**2 · 小林收到“等确认”后，小陈在会话 B 发**

```text
只做模拟估算。午餐 12 人，每份 32 元，预算 500 元。
请在这里回复总价和剩余预算，不要下单。
```

**3 · 小陈一发出消息，小林立刻回会话 A 发**

```text
改成 15 人，确认了。只在这里回复总价和剩余预算。
```

<details>
<summary><strong>展开对答案，满分 4 分</strong></summary>

| 每项 1 分 | 核对结果 |
| --- | --- |
| 等待确认 | A 收到确认提示，确认前没有收到报价。 |
| 更新人数 | A 收到总价 420 元，剩余 80 元。 |
| 另一单也完成 | B 收到总价 384 元，剩余 116 元。 |
| 分开交付 | 每个会话只收到一次最终报价，没看到另一单的信息。 |

先回复谁都可以。A 收到 336 元，说明沿用了旧人数。B 收到 480 元，可能把 A 的改动套到了 B 上。如果第三条到达前 B 已完成，这轮只能验证会话隔离，无法验证执行中被打断的表现。

</details>

如果有一项没通过，欢迎[反馈结果](https://github.com/octer-ai/skydive_worker/issues/new?title=Three-message%20test%20-%20)。只写分数、回复先后和虚构金额，省去真实姓名、聊天截图和会话 ID。单次结果只代表当次表现。
