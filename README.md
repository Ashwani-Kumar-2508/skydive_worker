<div align="center">
  <img src="docs/mark.svg" width="68" alt="">
  <h1>skydive_worker</h1>
  <p><strong>在飞书里 @ 一下，让 Skydive 在你的 Mac 上干活。</strong></p>
  <p>它读群聊、操作桌面、把结果发回原消息，还能记住上次踩过的坑。</p>
  <p>
    <a href="#安装">交给 Codex 安装</a> ·
    <a href="INSTALL.md">独立安装指南</a> ·
    <a href="docs/USAGE.md">使用手册</a> ·
    <a href="#路线图">路线图</a> ·
    <a href="LICENSE">MIT</a>
  </p>
</div>

> **周宁**　@小潜 帮我看看 GitHub，今天能发版吗？<br>
> **周宁**　@小潜 只看阻塞项，先别合并。<br>
> **小潜**　先别发。#128 的支付回调测试失败，#131 还差一位审核人批准。其余 4 个 PR 已通过检查。我没有合并代码。

[![工作台预览。左侧是飞书会话，中间是发版前的两次追问和原消息回复，右侧是尚未完成的 ToDo。](docs/workbench.png)](docs/workbench.png)

<p align="center"><sub>真实工作台界面，使用虚构的会话与任务。点击图片查看大图。</sub></p>

## 给 Skydive 一张办公桌

[Skydive](https://learn.chatgpt.com/docs/features/skydive) 已经会操作 Mac。这个项目给它一个收消息、记进度和交付结果的地方。你在手机上发消息，它在那台保持唤醒、已解锁的 Mac 上工作。

| 你在飞书里说 | 它可以怎么做 |
| --- | --- |
| 「把新旧两版首页都截给我。」 | 用同样的窗口宽度打开两个页面，截取指定区域，把两张图发回同一条消息下。 |
| 「等等，周报只算付费订单。」 | 查看刚收到的更改，在 ToDo 里更新统计口径，再继续手头的表格。群里追加要求时记得再次 @ 它。 |
| 「上次导出多算了一行，这次别忘了。」 | 核实原因，把「合并多张表时排除重复表头」整理进自进化记忆，下次直接带着这条经验工作。 |

**新消息只带来一句提醒。** 工作台收到私聊或群内明确的 @ 后，告诉 Skydive「你有新的工作消息，请查看工作窗口。」它自己看引用、翻历史、决定是否切换任务。工作指令要求它成功也回、失败也回，确认最终回复发出后才勾掉待办。会话中断时，工作台不会代它编写结果。

**Mac 上无需常开飞书客户端。** 飞书 CLI 以机器人身份收发消息。工作台使用 AppKit、WebKit 和 SQLite，不需要公网端口、单独的模型 API Key 或常驻的 Codex 进程。

## 安装

**把下面整段复制给目标 Mac 上的 Codex。** [独立安装指南](INSTALL.md) 从一台空白 Mac 写起，包含克隆、依赖、飞书应用、系统授权、编译、启动和原消息验收。

```text
请在这台 Mac 上安装并验收 octer-ai/skydive_worker。
读取 https://raw.githubusercontent.com/octer-ai/skydive_worker/main/INSTALL.md 并按顺序执行。
先检查已有安装和飞书身份，不覆盖原配置。需要我登录、扫码、授权或在飞书发验收消息时，告诉我当前一步，完成后继续。
用 --wait-reply 验证本次私聊收到了原消息回复 42。最后报告安装路径、检查结果和未完成项。
```

已有可用的 Skydive 和配置好的飞书机器人？可以直接在终端运行。

```bash
git clone https://github.com/octer-ai/skydive_worker.git
cd skydive_worker
bash install.sh --check && bash install.sh
```

按 [首次授权步骤](INSTALL.md#5-首次授权) 允许辅助功能并同步工作指令，再运行下方命令。它会生成一条专属于本次验收的私聊题，等你发给机器人。

```bash
/usr/bin/python3 scripts/verify.py --wait-reply
```

> [!IMPORTANT]
> 需要 macOS 26 或更高版本、能使用 Skydive 的 ChatGPT 桌面端和飞书应用。首次安装默认只有应用所有者能派活。Skydive 可以操作当前 Mac 已登录的应用，建议用独立的 macOS 工作账号。[开放给指定同事或群聊](docs/USAGE.md#使用范围) 前，请确认他们可以使用哪些数据和应用。

## 它会记住什么

| 工作日志 | 工作指令和知识库 | 自进化记忆 |
| --- | --- | --- |
| **这件事做到哪了** | **你希望它怎么做** | **下次怎样少踩一次坑** |
| 每项工作一条 ToDo，完成后勾选归档。 | 由你维护。写下工作边界、项目简称和资料位置。 | Skydive 可以自行合并、修正已验证的经验。长文只保留摘要、适用场景和文件路径。 |

工作指令、知识库和自进化记忆在保存时一起同步到 Skydive。所有会话共享这些内容。请勿写入凭据或私人资料。[了解字节额度、同步与清空记录](docs/USAGE.md#指令与记忆)

## 路线图

- [x] 飞书私聊和群内 @、追问与原消息回复
- [x] 批量截图、图片与文件发送，工作日志和自进化记忆
- [ ] **闲时梦境自进化**　待办清空后回顾工作，合并重复经验，整理过时结论
- [ ] **微信和 Slack**　从更多聊天工具接收任务，回到原会话交付

## 参与开发

欢迎提交 [Issue](https://github.com/octer-ai/skydive_worker/issues) 或 Pull Request。请用虚构会话复现问题，别把运行目录、聊天原文或私人截图带进仓库。提交前运行 `/usr/bin/python3 -m unittest -v`。[代码结构与运维](docs/USAGE.md#运维与开发)

[MIT License](LICENSE) · 社区独立项目，与 OpenAI 和飞书没有隶属关系。
