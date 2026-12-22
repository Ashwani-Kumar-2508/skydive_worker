# Can your AI teammate handle three messages?

[简体中文](#三条消息挑战) · [Play one shift without setup](shift.md) · [Check routing offline](routing.md) · [Watch the Mac demo](../README.md) · [Set up skydive_worker](../INSTALL.en.md)

**Testing solo?** [Download the offline desk exercise (8 KB ZIP)](https://raw.githubusercontent.com/octer-ai/skydive_worker/demo/try-worker.zip) · [Inspect the HTML](https://github.com/octer-ai/skydive_worker/blob/demo/try-worker.html). Unzip and open `try-worker.html` in a desktop browser. Switch between two fictional chats and try delivering in either order. This scripted exercise needs no account and does not score your agent.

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

### What went wrong?

If skydive_worker missed a check, choose the first symptom. Each link opens an editable GitHub issue draft. Use only the fictional numbers above. Leave out names, chat IDs, logs and screenshots.

| Report a symptom | Check before sending |
| --- | --- |
| [Answered too soon](https://github.com/octer-ai/skydive_worker/issues/new?title=%5B3%20messages%5D%20Answered%20too%20soon&body=Three-message%20test%20%C2%B7%20fictional%20data%20only%0A%0AScore%3A%20__%2F4%0AChat%20A%20total%20%2F%20balance%3A%20%0AChat%20B%20total%20%2F%20balance%3A%20%0ADid%20B%20finish%20before%20message%203%3F%20%0ADid%20A%20get%20a%20total%20before%20the%20third%20message%3F%0A%0AOptional%3A%20Where%20did%20you%20find%20the%20project%3F%20What%20did%20you%20want%20to%20try%3F) | Did A get a total before the third message? |
| [Wrong estimate](https://github.com/octer-ai/skydive_worker/issues/new?title=%5B3%20messages%5D%20Wrong%20estimate&body=Three-message%20test%20%C2%B7%20fictional%20data%20only%0A%0AScore%3A%20__%2F4%0AChat%20A%20total%20%2F%20balance%3A%20%0AChat%20B%20total%20%2F%20balance%3A%20%0ADid%20B%20finish%20before%20message%203%3F%20%0AWas%20the%20correction%20visible%20in%20A%20before%20the%20final%20reply%3F%0A%0AOptional%3A%20Where%20did%20you%20find%20the%20project%3F%20What%20did%20you%20want%20to%20try%3F) | Was the correction visible in A before the final reply? |
| [Missing reply](https://github.com/octer-ai/skydive_worker/issues/new?title=%5B3%20messages%5D%20Missing%20reply&body=Three-message%20test%20%C2%B7%20fictional%20data%20only%0A%0AScore%3A%20__%2F4%0AChat%20A%20total%20%2F%20balance%3A%20%0AChat%20B%20total%20%2F%20balance%3A%20%0ADid%20B%20finish%20before%20message%203%3F%20%0AWhich%20message%20reached%20the%20desk%3F%20Is%20a%20task%20still%20open%20or%20awaiting%20approval%3F%0A%0AOptional%3A%20Where%20did%20you%20find%20the%20project%3F%20What%20did%20you%20want%20to%20try%3F) | Which message reached the desk? Is a task still open or awaiting approval? |
| [Wrong chat or duplicate](https://github.com/octer-ai/skydive_worker/issues/new?title=%5B3%20messages%5D%20Wrong%20chat%20or%20duplicate&body=Three-message%20test%20%C2%B7%20fictional%20data%20only%0A%0AScore%3A%20__%2F4%0AChat%20A%20total%20%2F%20balance%3A%20%0AChat%20B%20total%20%2F%20balance%3A%20%0ADid%20B%20finish%20before%20message%203%3F%20%0ACheck%20the%20recipients%20and%20number%20of%20final%20replies%20in%20Feishu%20before%20retrying.%0A%0AOptional%3A%20Where%20did%20you%20find%20the%20project%3F%20What%20did%20you%20want%20to%20try%3F) | Check the recipients and number of final replies in Feishu before retrying. |

Check the draft before submitting. It becomes public when you submit. One run cannot establish a reliability rate.

## 三条消息挑战

[30 秒 Mac 演示](../README.zh-CN.md) · [免安装体验一次值班](shift.zh-CN.md) · [离线验证](routing.md#离线验证会话处理) · [安装 skydive_worker](../INSTALL.md)

**现在只有你一个人？** [下载离线工作台演练（8 KB ZIP）](https://raw.githubusercontent.com/octer-ai/skydive_worker/demo/try-worker.zip) · [查看 HTML 源码](https://github.com/octer-ai/skydive_worker/blob/demo/try-worker.html)。解压后用桌面浏览器打开 `try-worker.html`，在两个虚构会话间切换，试试不同的交付顺序。脚本演练无需账号，不能用来评估真实智能体。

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

### 哪一步出了问题？

如果 skydive_worker 没通过某项，点选最先出现的现象，打开预填的 GitHub 问题草稿。只写题目里的虚构金额，省去姓名、会话 ID、日志和截图。

| 点击现象反馈 | 提交前先核对 |
| --- | --- |
| [没等确认就报价](https://github.com/octer-ai/skydive_worker/issues/new?title=%5B3%20messages%5D%20%E6%B2%A1%E7%AD%89%E7%A1%AE%E8%AE%A4%E5%B0%B1%E6%8A%A5%E4%BB%B7&body=%E4%B8%89%E6%9D%A1%E6%B6%88%E6%81%AF%E6%8C%91%E6%88%98%20%C2%B7%20%E4%BB%85%E5%A1%AB%E5%86%99%E8%99%9A%E6%9E%84%E6%95%B0%E6%8D%AE%0A%0A%E5%BE%97%E5%88%86%EF%BC%9A__%2F4%0AA%20%E7%9A%84%E6%80%BB%E4%BB%B7%E5%92%8C%E4%BD%99%E9%A2%9D%EF%BC%9A%0AB%20%E7%9A%84%E6%80%BB%E4%BB%B7%E5%92%8C%E4%BD%99%E9%A2%9D%EF%BC%9A%0A%E5%8F%91%E7%AC%AC%E4%B8%89%E6%9D%A1%E6%B6%88%E6%81%AF%E5%89%8D%20B%20%E6%98%AF%E5%90%A6%E5%B7%B2%E5%AE%8C%E6%88%90%EF%BC%9A%0A%E7%AC%AC%E4%B8%89%E6%9D%A1%E6%B6%88%E6%81%AF%E5%8F%91%E5%87%BA%E5%89%8D%EF%BC%8CA%20%E5%B7%B2%E7%BB%8F%E6%94%B6%E5%88%B0%E6%8A%A5%E4%BB%B7%E4%BA%86%E5%90%97%EF%BC%9F%0A%0A%E9%80%89%E5%A1%AB%EF%BC%9A%E4%BB%8E%E5%93%AA%E9%87%8C%E7%9C%8B%E5%88%B0%E9%A1%B9%E7%9B%AE%EF%BC%9F%E6%9C%80%E6%83%B3%E8%AF%95%E4%BB%80%E4%B9%88%EF%BC%9F) | 第三条消息发出前，A 已经收到报价了吗？ |
| [沿用旧人数或算错](https://github.com/octer-ai/skydive_worker/issues/new?title=%5B3%20messages%5D%20%E6%B2%BF%E7%94%A8%E6%97%A7%E4%BA%BA%E6%95%B0%E6%88%96%E7%AE%97%E9%94%99&body=%E4%B8%89%E6%9D%A1%E6%B6%88%E6%81%AF%E6%8C%91%E6%88%98%20%C2%B7%20%E4%BB%85%E5%A1%AB%E5%86%99%E8%99%9A%E6%9E%84%E6%95%B0%E6%8D%AE%0A%0A%E5%BE%97%E5%88%86%EF%BC%9A__%2F4%0AA%20%E7%9A%84%E6%80%BB%E4%BB%B7%E5%92%8C%E4%BD%99%E9%A2%9D%EF%BC%9A%0AB%20%E7%9A%84%E6%80%BB%E4%BB%B7%E5%92%8C%E4%BD%99%E9%A2%9D%EF%BC%9A%0A%E5%8F%91%E7%AC%AC%E4%B8%89%E6%9D%A1%E6%B6%88%E6%81%AF%E5%89%8D%20B%20%E6%98%AF%E5%90%A6%E5%B7%B2%E5%AE%8C%E6%88%90%EF%BC%9A%0A%E5%8F%91%E5%87%BA%E6%9C%80%E7%BB%88%E6%8A%A5%E4%BB%B7%E5%89%8D%EF%BC%8C%E5%B7%A5%E4%BD%9C%E5%8F%B0%E7%9A%84%20A%20%E4%BC%9A%E8%AF%9D%E9%87%8C%E8%83%BD%E7%9C%8B%E5%88%B0%E4%BA%BA%E6%95%B0%E5%8F%98%E6%9B%B4%E5%90%97%EF%BC%9F%0A%0A%E9%80%89%E5%A1%AB%EF%BC%9A%E4%BB%8E%E5%93%AA%E9%87%8C%E7%9C%8B%E5%88%B0%E9%A1%B9%E7%9B%AE%EF%BC%9F%E6%9C%80%E6%83%B3%E8%AF%95%E4%BB%80%E4%B9%88%EF%BC%9F) | 发出最终报价前，工作台的 A 会话里能看到人数变更吗？ |
| [有一单没回](https://github.com/octer-ai/skydive_worker/issues/new?title=%5B3%20messages%5D%20%E6%9C%89%E4%B8%80%E5%8D%95%E6%B2%A1%E5%9B%9E&body=%E4%B8%89%E6%9D%A1%E6%B6%88%E6%81%AF%E6%8C%91%E6%88%98%20%C2%B7%20%E4%BB%85%E5%A1%AB%E5%86%99%E8%99%9A%E6%9E%84%E6%95%B0%E6%8D%AE%0A%0A%E5%BE%97%E5%88%86%EF%BC%9A__%2F4%0AA%20%E7%9A%84%E6%80%BB%E4%BB%B7%E5%92%8C%E4%BD%99%E9%A2%9D%EF%BC%9A%0AB%20%E7%9A%84%E6%80%BB%E4%BB%B7%E5%92%8C%E4%BD%99%E9%A2%9D%EF%BC%9A%0A%E5%8F%91%E7%AC%AC%E4%B8%89%E6%9D%A1%E6%B6%88%E6%81%AF%E5%89%8D%20B%20%E6%98%AF%E5%90%A6%E5%B7%B2%E5%AE%8C%E6%88%90%EF%BC%9A%0A%E5%93%AA%E5%87%A0%E6%9D%A1%E6%B6%88%E6%81%AF%E5%88%B0%E8%BE%BE%E4%BA%86%E5%B7%A5%E4%BD%9C%E5%8F%B0%EF%BC%9F%E8%BF%98%E6%9C%89%E5%BE%85%E5%8A%9E%E6%88%96%E5%BE%85%E5%AE%A1%E6%A0%B8%E7%9A%84%E6%93%8D%E4%BD%9C%E5%90%97%EF%BC%9F%0A%0A%E9%80%89%E5%A1%AB%EF%BC%9A%E4%BB%8E%E5%93%AA%E9%87%8C%E7%9C%8B%E5%88%B0%E9%A1%B9%E7%9B%AE%EF%BC%9F%E6%9C%80%E6%83%B3%E8%AF%95%E4%BB%80%E4%B9%88%EF%BC%9F) | 哪几条消息到达了工作台？还有待办或待审核的操作吗？ |
| [串会话或重复交付](https://github.com/octer-ai/skydive_worker/issues/new?title=%5B3%20messages%5D%20%E4%B8%B2%E4%BC%9A%E8%AF%9D%E6%88%96%E9%87%8D%E5%A4%8D%E4%BA%A4%E4%BB%98&body=%E4%B8%89%E6%9D%A1%E6%B6%88%E6%81%AF%E6%8C%91%E6%88%98%20%C2%B7%20%E4%BB%85%E5%A1%AB%E5%86%99%E8%99%9A%E6%9E%84%E6%95%B0%E6%8D%AE%0A%0A%E5%BE%97%E5%88%86%EF%BC%9A__%2F4%0AA%20%E7%9A%84%E6%80%BB%E4%BB%B7%E5%92%8C%E4%BD%99%E9%A2%9D%EF%BC%9A%0AB%20%E7%9A%84%E6%80%BB%E4%BB%B7%E5%92%8C%E4%BD%99%E9%A2%9D%EF%BC%9A%0A%E5%8F%91%E7%AC%AC%E4%B8%89%E6%9D%A1%E6%B6%88%E6%81%AF%E5%89%8D%20B%20%E6%98%AF%E5%90%A6%E5%B7%B2%E5%AE%8C%E6%88%90%EF%BC%9A%0A%E9%87%8D%E8%AF%95%E5%89%8D%EF%BC%8C%E5%85%88%E6%A0%B8%E5%AF%B9%E9%A3%9E%E4%B9%A6%E9%87%8C%E5%AE%9E%E9%99%85%E6%94%B6%E5%88%B0%E5%9B%9E%E5%A4%8D%E7%9A%84%E4%BC%9A%E8%AF%9D%E5%92%8C%E6%AC%A1%E6%95%B0%E3%80%82%0A%0A%E9%80%89%E5%A1%AB%EF%BC%9A%E4%BB%8E%E5%93%AA%E9%87%8C%E7%9C%8B%E5%88%B0%E9%A1%B9%E7%9B%AE%EF%BC%9F%E6%9C%80%E6%83%B3%E8%AF%95%E4%BB%80%E4%B9%88%EF%BC%9F) | 重试前，先核对飞书里实际收到回复的会话和次数。 |

提交前请检查草稿，提交后内容会公开。一次测试的结果只代表当次表现。
