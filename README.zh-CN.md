<div align="center">
  <img src="docs/mark.svg" width="68" alt="">
  <h1>skydive_worker</h1>
  <p><strong>给 Skydive 一张办公桌</strong></p>
  <p>为 Skydive 打造的开源办公软件，把同事的消息、工作队列、工作日志和自进化记忆放在同一张办公桌上。</p>
  <p>同事随时能追加任务、修改要求。Skydive 可以接下新活，回头继续没做完的事，再把结果交回各自的会话。</p>
  <p><strong><a href="https://octer-ai.github.io/skydive_worker/?start=handoff&amp;lang=zh">打开网页，接手两条待办 →</a></strong><br>一位同事改了日期，另一位还在等报价。试试先交付哪一份。模拟演练，无需登录或下载。</p>
  <p><a href="README.md">English</a> · <a href="#安装">交给 Codex 安装</a> · <a href="INSTALL.md">独立安装指南</a> · <a href="docs/USAGE.md">使用手册</a> · <a href="#路线图">路线图</a> · <a href="LICENSE">MIT</a></p>
</div>

> [!TIP]
> **专用 Mac 推荐搭配 · [Skydive Approve for Me](https://github.com/octer-ai/skydive-approve-for-me)**<br>
> 离开电脑后，Skydive 可能停下来等你确认。Octer 的这款开源工具可以自动点击 `Approve` 或回复 Skydive 的悬浮提示。需单独安装，两项功能可分别开启。[中文安装指南](https://github.com/octer-ai/skydive-approve-for-me/blob/main/docs/README.zh-CN.md)<br>
> **工具不会判断请求内容，默认回复会同意继续执行。** 请仅在允许无人值守审批的环境中使用。

## 同事同时派活，Skydive 怎么一件不漏？

同一台 Mac 上，左边的 Worker 接收飞书消息，Skydive 操作应用，顶部状态条显示当前工作。留意右侧两条任务的变化。即使有人临时改需求，另一项待办也还在。

https://github.com/user-attachments/assets/99911fd9-806b-4920-b8e8-e39759c4a5da

**30 秒 · 中文旁白和字幕** · [下载短片 MP4](https://raw.githubusercontent.com/octer-ai/skydive_worker/demo/Skydive-Worker-Mac-30s-zh.mp4) · [B 站播放](https://www.bilibili.com/video/BV1EgUZzaEwo/) · [完整实录与时间线 · 2 分 47 秒](docs/DEMO.md) · [下载 2K 原片](https://raw.githubusercontent.com/octer-ai/skydive_worker/demo/late-set-2k.mp4) · [工作台截图](docs/workbench.png)

| 短片时间 | 看点 |
| --- | --- |
| 00:03 | **从聊天到工作计划。** 同事在飞书派活，Skydive 分别记下谁提的需求、进展到哪一步。 |
| 00:09 | **随时改需求，其他任务不丢。** 一项工作有变动，另一项仍在待办里。做完后，各自回到原会话交付。 |
| 00:19 | **把经验留给下一次。** Skydive 把这次学到的检查方法写进自进化记忆，遇到同类工作就能复用。 |

<sub>剪自 Mac 引导演示，飞书会话由本地模拟，任务状态为后期标注。Skydive 在一台 Mac 上切换执行多项工作。完整实录保留原始顺序和速度。</sub>

**[换你来值班](docs/shift.zh-CN.md)** · 片子剪好了，同事突然改期。你会发哪个文件，把哪条经验留给下次？在 GitHub 上点选三次，免安装。

**[试试三条消息挑战](docs/three-messages.md#三条消息挑战)** · 两个会话都报了 12 人，一个临时改成 15 人。你的 AI 会把两单都改了吗？复制三句话，看看能拿几分。

## 像同事一样把事情跟到底

[Skydive](https://learn.chatgpt.com/docs/features/skydive) 会操作 Mac。skydive_worker 给它一张自己的办公桌。左边是会话，中间读消息、发文件，右边放着今天还没做完的事。

| 办公桌上有什么 | 同事临时改了需求，会发生什么 |
| --- | --- |
| **聊天窗口** | 新消息到达，工作台提醒 Skydive 回来看。它能翻历史、看引用，没看懂就在原会话里问。 |
| **工作队列与日志** | 每件事一条 ToDo，记下谁提的、做到哪一步、还差什么。有人插话，它可以先回应，再回来接着做。成功、失败或取消都要回复，确认回复发出后才勾选归档。 |
| **[日程](docs/USAGE.md#日程)** | “接下来半年，每周一早上把周报发到项目群。”Skydive 可以自己安排日程，按时接到任务，做完回到指定会话反馈。 |
| **自进化记忆** | 同一类错误有了可靠的解决办法，它可以自己把经验写下来，下一次接活就能用上，也可以继续修正。 |

队列让未完成的工作一直可见。Skydive 结合上下文决定继续、暂停还是改做别的事。提醒无法保证立刻中止已开始的操作。

## 把团队的聊天渠道接进来

同事照常在飞书里派活、收结果。Skydive 在工作台里就能对照聊天记录、工作队列和日志，跟进最新要求。

- **飞书 · 已支持**　私聊或群内 @ 派活。群里有新要求时，再 @ 一次。Skydive 可自行判断直接发送还是引用回复，支持文字、图片和文件。
- **微信、Slack · 计划接入**　目标是把更多渠道的对话接到同一张办公桌上。

当前版本通过飞书 CLI 以机器人身份收发消息。Mac 上无需常开飞书客户端。工作台使用 AppKit、WebKit 和 SQLite，不需要公网端口、单独的模型 API Key 或常驻的 Codex 进程。

## 从记住一次教训，到改进下一次做法

**基础自进化 · 开源版已支持**　在[完整实录的 01:47](docs/DEMO.md)，Peter 把临时改版时学到的验片方法写进了「自进化记忆」。下个项目的日期会变，检查方法却能复用。临时改版后，按最新要求核对片尾，回放剪辑点，再确认发出去的是新版。保存后，这条经验会随工作指令同步到 Skydive。

**递归自进化 · 计划接入 Octer 云端 RSIaaS**　如果每次都检查了片尾，偶尔还是发错文件，下一次该改哪一步？我们计划让数字员工根据后续任务的结果，反过来检验并改进自己的检查方法。比如，把「回看时间线」补成「发送前打开即将上传的 MP4，核对最后一帧」，再用下一次交付验证这条新经验。目标是让同类错误越来越少。

云端接入将是可选项。当前版本无需连接 Octer 即可使用基础自进化。

[了解更多 Octer RSI](https://octer.ai/rsi-lab)

## 安装

工作台支持简体中文和 English。点右上角的语言按钮即可切换，原有消息、草稿和记忆保持原文。

> [!WARNING]
> 首次安装时，若 Skydive 自定义指令为空，工作台会自动写入[中文](WORK_RULES.md)或[英文](WORK_RULES.en.md)初始指令。模板包含对发送消息、附件和登录等操作的广泛授权，并允许记录私密信息与凭证。请在安装前阅读模板。之后可自行编辑。在「指令与记忆 → 工作指令」点「查看初始工作指令」，可在只读弹窗中切换语言并复制原文。

**把下面整段复制给目标 Mac 上的 Codex。** [独立安装指南](INSTALL.md) 从一台空白 Mac 写起，包含克隆、依赖、飞书应用、系统授权、编译、启动和原消息验收。

```text
在这台 Mac 上安装 skydive_worker。请直接执行以下命令，保留已有配置，由我在弹窗里绑定飞书和授权。报告安装结果和待办，未验收请勿声称收发成功。
d=$(mktemp -d) && curl -fsSL --retry 3 https://raw.githubusercontent.com/octer-ai/skydive_worker/main/setup.sh -o "$d/setup.sh" && bash "$d/setup.sh"
```

安装器会检查开发工具、ChatGPT 和飞书 CLI。登录并打开 Skydive，按系统提示授权。在自动弹出的工作台扫码新建应用或连接已有应用。关闭窗口后重新运行同一条提示词即可继续。

已有可用的 Skydive 和配置好的飞书机器人？可以直接在终端运行。

```bash
git clone --single-branch https://github.com/octer-ai/skydive_worker.git
cd skydive_worker
bash install.sh --check && bash install.sh
```

按 [首次授权步骤](INSTALL.md#5-首次授权) 允许辅助功能并同步工作指令，再运行下方命令。它会生成一条专属于本次验收的私聊题，等你发给机器人。

```bash
/usr/bin/python3 scripts/verify.py --wait-reply
```

> [!IMPORTANT]
> 需要 macOS 26 或更高版本、具备 Skydive 权限的账号和飞书账号。首次安装默认只有应用所有者能派活。Skydive 可以操作当前 Mac 已登录的应用，建议用独立的 macOS 工作账号。[开放给指定同事或群聊](docs/USAGE.md#使用范围) 前，请确认他们可以使用哪些数据和应用。

## 它会记住什么

工作指令、知识库和自进化记忆分别可写 3,000、2,900 和 4,000 个 UTF-8 字节，标题和换行另预留 100 字节。

| 工作日志 | 工作指令和知识库 | 自进化记忆 |
| --- | --- | --- |
| **这件事做到哪了** | **你希望它怎么做** | **下次怎样少踩一次坑** |
| 每项工作一条 ToDo，完成后勾选归档。 | 由你维护。写下工作边界、项目简称和资料位置。 | Skydive 可以自行合并、修正已验证的经验。长文只保留摘要、适用场景和文件路径。 |

工作指令、知识库和自进化记忆在保存时一起同步到 Skydive。所有会话共享这些内容。请勿写入凭据或私人资料。[了解字节额度、同步与清空记录](docs/USAGE.md#指令与记忆)

## 路线图

- [x] 飞书私聊和群内 @、追问与原消息回复
- [x] 批量截图、图片与文件发送，工作日志和自进化记忆
- [ ] **Octer 云端 RSIaaS**　可选接入递归自进化，用后续任务的结果持续改进工作方法
- [ ] **闲时梦境自进化**　待办清空后回顾工作，合并重复经验，整理过时结论
- [ ] **微信和 Slack**　从更多聊天工具接收任务，回到原会话交付

## 参与开发

想介绍这个项目？[下载媒体素材包（ZIP，约 43 MB）](https://codeload.github.com/octer-ai/skydive_worker/zip/refs/heads/media-kit)，内含中英文横竖版短片、字幕、截图和项目简介。解压后打开「中文.html」即可离线预览。

如果它帮你省下了回到电脑前处理事情的时间，欢迎点个 Star。也欢迎分享你交给它的第一件事，尤其是没做成的那件。

欢迎提交 [Issue](https://github.com/octer-ai/skydive_worker/issues) 或 Pull Request。请用虚构会话复现问题，别把运行目录、聊天原文或私人截图带进仓库。提交前运行 `/usr/bin/python3 -m unittest -v`。[代码结构与运维](docs/USAGE.md#运维与开发)

[MIT License](LICENSE) · 社区独立项目，与 OpenAI 和飞书没有隶属关系。
