# 在一台新 Mac 上安装 skydive_worker

[English installation guide](INSTALL.en.md) · [返回首页](README.zh-CN.md)

## 一次安装

在目标 Mac 上把下面这段发给 Codex。已有最新源码时直接执行 `bash setup.sh`。

```text
在这台 Mac 上安装 skydive_worker。请直接执行以下命令，保留已有配置，由我在弹窗里绑定飞书和授权。报告安装结果和待办，未验收请勿声称收发成功。
d=$(mktemp -d) && curl -fsSL --retry 3 https://raw.githubusercontent.com/octer-ai/skydive_worker/main/setup.sh -o "$d/setup.sh" && bash "$d/setup.sh"
```

安装器会检查开发工具、ChatGPT 和飞书 CLI。登录并打开 Skydive，按系统提示授权。在自动弹出的工作台扫码新建应用或连接已有应用。关闭窗口后重新运行同一条提示词即可继续。

独立脚本会新建源码目录。缺少 ChatGPT 且有 Applications 写入权限时会下载含 Skydive 的桌面版并核验签名和应用身份。遇到旧版本会保留原应用并等待手动更新。

- **INSTALLED_WAITING_FOR_FEISHU** 表示绑定窗口已响应。使用应用所有者账号确认并按提示完成发布，Codex 退出后仍会自动复查。
- **INSTALLED_PENDING** 表示还有检查未通过。**READY** 表示本机就绪。在输出的 WORKER_SOURCE 目录执行 `/usr/bin/python3 scripts/verify.py --wait-reply` 验收真实私聊。
- 升级前先保存草稿，在新版源码目录执行 `bash setup.sh --upgrade`。

首次同步只填入空白指令。[初始模板](WORK_RULES.md)包含发送、登录等广泛授权，允许记录隐私和凭证，请在安装前核对。

## 手动安装与收发验收

下文用于排障、手动安装和收发验收。跳过上面已完成的步骤。

这份指南可单独交给目标 Mac 上的 Codex。目标是让应用所有者私聊飞书机器人，Skydive 在本机读到消息，机器人在**同一条消息下回复 42**。成功编译、窗口出现或飞书显示已连接，都只是中间步骤。

| 已有条件 | 从这里开始 |
| --- | --- |
| 新 Mac | [检查 Skydive 和开发工具](#1-确认这台-mac-能跑-skydive) |
| 已有 Skydive、飞书机器人和 CLI | [克隆源码](#2-取源码并检查已有安装)，核对身份后[运行预检](#4-预检通过再安装) |
| 工作台已安装且已同步 | [验收真实私聊](#6-验收一条真实私聊) |

**给 Codex 的执行约定**　请实际执行下面的检查与安装。每一步以检查结果决定是否跳过。遇到本人登录、扫码、系统授权或企业审批时，告诉用户具体要点哪里，完成后接着做。遇到错误先看文末故障表，从失败步骤恢复。不要索取密码、App Secret、验证码或令牌，不要覆盖现有配置，也不要擅自开放给全公司。

## 1. 确认这台 Mac 能跑 Skydive

在目标 Mac 的**本地图形登录会话**里以日常用户操作，保持联网、唤醒和解锁。不要用 `sudo` 安装工作台。无需飞书桌面客户端、Homebrew、Node.js、额外的模型 API Key 或公网回调地址。

```bash
sw_vers -productVersion
uname -m
xcode-select -p
```

- 按 [OpenAI 的 Skydive 使用条件](https://learn.chatgpt.com/docs/features/skydive)，需要 macOS 26 或更新版本及具备 Skydive 权限的账号。在「应用程序」中安装或更新 [ChatGPT 桌面端](https://chatgpt.com/download/)，确认路径为 `/Applications/ChatGPT.app`。
- **先确认能打开 Skydive。** 打开 Mac 版 ChatGPT，在侧边栏底部的个人资料旁点 **Skydive**。如果没有这个按钮，先检查当前账号和工作区，再从应用菜单选择 **Check for Updates**（检查更新），完全退出并重新打开 ChatGPT。仍找不到时，请按[官方使用条件](https://help.openai.com/en/articles/20001745-using-skydive-on-your-mac)核对套餐、席位和地区。确认能打开 Skydive 再继续。
- 如果 `xcode-select -p` 失败，运行 `xcode-select --install`，由用户在弹窗完成安装。安装结束后再继续，不能只看命令退出码。

```bash
git --version
xcrun swiftc --version
/usr/bin/python3 -c 'import sqlite3, sys; print(sys.version)'
open -a ChatGPT
```

请用户在 ChatGPT 中打开 **Skydive**，按提示授予屏幕录制和电脑控制权限。展开顶部的文字输入框，保持空白。若已有草稿，请用户先自行处理。文字模式无需麦克风。

## 2. 取源码并检查已有安装

已在本仓库中就直接使用当前目录。首次克隆推荐放在 `~/Developer`，避免「文稿」目录单独的访问授权。

```bash
mkdir -p "$HOME/Developer"
git clone --single-branch https://github.com/octer-ai/skydive_worker.git "$HOME/Developer/skydive_worker"
cd "$HOME/Developer/skydive_worker"
```

若目录已存在，先运行 `git -C "$HOME/Developer/skydive_worker" remote -v` 和 `git -C "$HOME/Developer/skydive_worker" status --short --branch`。确认是本仓库再复用，保留本地改动。需要更新干净的 main 分支时使用 `git pull --ff-only`。目录属于其他项目时换用新的空目录。

**下文所有命令都在仓库根目录执行。** Codex 若每次打开新 shell，须指定同一工作目录。以下检查不会写入飞书。

```bash
test -f install.sh && test -f scripts/verify.py
/usr/bin/python3 -m unittest -q
bash service.sh status
```

首次运行显示「已停止」是正常的。已有运行中的工作台时先执行 `/usr/bin/python3 scripts/verify.py`。检查通过且只需确认可用时，直接去第 6 步。若要更新，请先让用户保存窗口中的草稿。已有工作台的配置、日志和消息位于 `~/Library/Application Support/FeishuSkydive/`，不要删除或复制进仓库。

## 3. 绑定飞书应用

### 安装或复用飞书 CLI

```bash
bash scripts/install-lark-cli.sh
export PATH="$PATH:$HOME/.local/bin"
lark-cli --version
lark-cli profile list
```

脚本优先复用已有命令。没有时从 [larksuite/cli 官方发布页](https://github.com/larksuite/cli/releases/tag/v1.0.100) 下载匹配架构的 1.0.100 二进制包，核对 SHA-256 后安装到 `~/.local/bin`。首次运行 `profile list` 可能提示未配置应用，按下一节新建即可。换 shell 后若命令找不到，重新执行上面的 `export`。安装器本身也会查找这个目录。

### 只选一种绑定方式

| 当前情况 | 执行方式 |
| --- | --- |
| 已有目标应用的 CLI 配置 | 直接运行 `lark-cli auth status`，核对当前应用和用户。不要重新初始化或缩小已有授权。 |
| 从零开始，没有应用 | 运行 `lark-cli config init --new --brand feishu`。保持进程运行，打开它输出的验证链接，让应用所有者完成飞书确认。 |
| 已有自建应用，未在 CLI 中配置 | 由应用所有者在本机交互终端执行 `lark-cli config init`，选择已有应用。在本机提示中输入凭据，不要粘贴到 Codex 或仓库。 |
| 当前 CLI 绑定了别的应用 | 先让用户确认目标。不要覆盖或切换其他业务正在使用的配置。建议给数字员工使用独立的 macOS 用户。 |

新配置若尚未登录，请使用**应用所有者**身份运行以下命令。保留进程，打开 CLI 给出的设备授权链接，由用户确认。工作台核对的是应用所有者的 Open ID，实际收发使用机器人身份。已有用户授权时先做第 4 步的预检，避免重复登录改变权限。

```bash
lark-cli auth login --scope auth:user.id:read
lark-cli auth status
```

如果新应用尚未发布导致登录失败，先完成下面的发布，再重试登录。若提示钥匙串访问，由用户核实请求方是飞书 CLI 后自行决定。不要把授权链接或完整身份输出放进公开日志。[飞书 CLI 官方指南](https://github.com/larksuite/cli/blob/main/README.zh.md)

### 核对机器人、事件和权限

打开[飞书开放平台](https://open.feishu.cn/app)，选择与 CLI 当前 App ID 匹配的应用。通过 CLI 新建的应用可能已具备以下配置，先检查，缺什么补什么。若使用已有应用且它正在通过 Webhook 服务其他业务，不要直接改订阅方式，请先与所有者确认。

1. 在「添加应用能力」启用**机器人**。记下机器人名称，验收时由应用所有者私聊它。
2. **一次导入全部工作台权限**。在仓库根目录运行下方命令，或打开 [feishu-scopes.json](feishu-scopes.json) 复制全文。在「权限管理 → 批量操作 → 批量导入/导出权限 → 导入」粘贴 JSON，点「下一步」核对并确认新增权限。已有权限会保留，已齐全可跳过。模板只申请应用身份权限。完整群聊功能会在本机保留授权范围内的群消息，包括未 @ 机器人的消息，部署前请确认数据使用范围。

   ```bash
   pbcopy < feishu-scopes.json
   ```

3. 在「事件与回调 → 事件配置」选择[使用长连接接收事件](https://open.feishu.cn/document/ukTMukTMukTM/uYDNxYjL2QTM24iN0EjN/event-subscription-configure-)，订阅[接收消息](https://open.feishu.cn/document/server-docs/im-v1/message/events/receive) `im.message.receive_v1`。
4. 如有待发布的改动，在「版本管理与发布」核对变更后创建并发布版本，确保可用范围包含应用所有者。若控制台已显示生效，无需重复发布。若需管理员审批，等正式生效后继续。首次验收用私聊，后续需要群聊时再把机器人加入群。

| 用途 | 权限标识 |
| --- | --- |
| 应用资料与机器人身份 | `application:application:self_manage`、`application:bot.basic_info:read` |
| 私聊收件、机器人回复 | `im:message.p2p_msg:readonly`、`im:message:send_as_bot` |
| 消息详情与会话资料 | `im:message:readonly`、`im:chat:read` |
| 群内明确 @ 机器人 | `im:message.group_at_msg:readonly` |
| 上传或读取图片、附件 | `im:resource` |
| 查看群成员和机器人 | `im:chat.members:read` |
| 群聊实时上下文和历史 | `im:message.group_msg`，在本机保存授权范围内的普通群消息。群内只有明确 @ 机器人才触发提醒。首次私聊验收不需要 |

## 4. 预检通过再安装

**安装前请阅读[中文初始指令](WORK_RULES.md)或[英文初始指令](WORK_RULES.en.md)。** 两版均包含对发送、登录等操作的广泛授权，允许记录私密信息和凭证。指令和记忆会同步至 Skydive，在会话间共享。若需收窄范围，可在首次安装前修改对应模板。建议只在系统「密码」中保管凭据。

```bash
bash install.sh --check && bash install.sh
```

**选择语言**　全新安装跟随 Mac 的首选语言，中文系统使用中文，其他系统使用英文。需要指定中文时，第二条命令用 `SKYDIVE_WORKER_LANG=zh bash install.sh`，英文用 `SKYDIVE_WORKER_LANG=en bash install.sh`。首次安装会选择对应的工作指令模板。升级会保留已有工作指令。显式指定语言会覆盖已保存的界面语言。升级时请省略语言参数以保留原有选择，未设置过语言的旧版仍使用中文。

安装后点工作台右上角 **English** 或 **中文** 即可切换并记住选择，无需重启。切换只改变界面。飞书消息、待办、草稿、工作指令、知识库和记忆会保留原文。

预检核对本机依赖、应用所有者、机器人身份、回复权限和已发布的收件事件，不会发送消息或重启服务。预检会集中列出缺失权限。要使用全部功能，请批量导入同一文件并等权限生效后重跑预检。私聊预检通过不代表所有群权限已开通。安装器编译工作台、为本机应用签名，在当前用户下注册登录启动项。**不要另开一个长期运行的事件消费者**。

```bash
bash service.sh status
```

首次启动可能需要几秒钟生成状态文件。看到工作台窗口后继续，未授权时 `rules` 为 `false` 或 `skydive` 为 `accessibility` 都有可能。

## 5. 首次授权

**这一步需要本人在 Mac 上操作。** 下面两处授权分别属于工作台和 Skydive。

1. 打开 **System Settings → Privacy & Security → Accessibility**（系统设置 → 隐私与安全性 → 辅助功能）。为 **FeishuSkydive** 打开开关。若列表中没有它，点 **+**，用 **⌘⇧G** 输入 `~/Applications/FeishuSkydive.app` 添加。只给 ChatGPT 或终端授权不能完成这一步。
2. 保持 ChatGPT 主窗口可用，展开 Skydive 文字输入框并保持空白。首次安装时，工作台会自动将选定语言的初始指令写入空白的 Skydive 自定义指令并回读核对。等待顶部显示已就绪。若未能退出设置，点击 ChatGPT 中的 Back to app。
3. 已有不同的原生指令或正在编辑时，自动同步会保留原文。需要手动同步时，先将要保留的内容整合到**数字员工工作台 → 指令与记忆**。核对三项内容后，点**保存并同步**会覆盖 Skydive 原生指令，包括编辑框里未保存的修改。任何能操作已解锁桌面的人都能执行这个操作。
4. 后续可随时修改「工作指令」。点「查看初始工作指令」，在只读弹窗中选择中文或 English，再点「复制」即可复制全文。需要使用时自行粘贴、编辑，点「保存并同步」后生效。

## 6. 验收一条真实私聊

```bash
/usr/bin/python3 scripts/verify.py --wait-reply
```

1. 命令最多等待 60 秒检查后台状态。就绪后输出一行含随机验收编号的题目。**Codex 要保持这个进程运行，并立即把这行题目交给用户**，不要等命令结束才展示。可用短时间轮询读取输出。
2. 请应用所有者在 3 分钟内用手机或电脑上的飞书，把整行原样私聊给第 3 步的机器人。不要用群聊或机器人身份自发自收。
3. 脚本只读本机状态，核对本次私聊、Skydive 提醒和该消息下发送成功的 `42` 回复。它不会代发消息。请在飞书也确认看到回复。只检查环境时运行 `/usr/bin/python3 scripts/verify.py`，这不能代替私聊验收。

验收会话出现后，工作台顶部的「日程」即可绑定此私聊或已有群聊，无需额外的定时服务或权限。详见[日程用法](docs/USAGE.md#日程)。默认[每周复盘](docs/USAGE.md#总结归档与每周复盘)在周一凌晨 4 点执行，总结仅保存在本机，超过 72 小时未更新的待办会由 Skydive 核对后在原会话询问是否继续。可在「日程」修改或删除。升级保留已有工作指令。

**交付时**报告仓库路径、机器人名称、服务与指令状态、验收结果。若仍在等待审批或用户操作，写明卡在哪一步和恢复命令。未看到对应的回复时，不要报「已跑通」。

首条回复没跑通，可以[提交安装问题](https://github.com/octer-ai/skydive_worker/issues/new?template=first-run.yml)，只选卡住的步骤，简述现象。内容会公开，请勿附聊天原文、日志、截图、凭证或验收编号。

## 卡住时从这里恢复

| 现象 | 下一步 |
| --- | --- |
| 飞书绑定失败 | 检查 `lark-cli auth status` 中的应用与所有者。已有绑定不匹配时保留原配置，核对身份，不要删库重装。 |
| 收件预检失败 | 执行 `lark-cli event consume im.message.receive_v1 --as bot --dry-run`，查看权限和事件检查项。确认是长连接、事件已添加、版本已发布。若不支持 `--dry-run`，用官方 CLI 的 `lark-cli update` 更新后重试。 |
| 控制台提示未建立长连接 | 在已配置目标应用的终端运行 `lark-cli event consume im.message.receive_v1 --as bot --timeout 2m >/dev/null`，保持连接期间在控制台保存订阅。若 CLI 在连接前就报事件未发布，优先使用飞书 CLI 新建应用的配置流程或由应用管理员核对连接方式。临时监听结束后再安装。 |
| 工作台未出现或状态过期 | 运行 `bash service.sh start`、`bash service.sh status`。检查 `~/Library/Application Support/FeishuSkydive/service.log` 最近几行，不公开日志内容。 |
| `skydive` 显示 `accessibility`、`window`、`draft`、`closed` | 分别检查工作台辅助功能授权、展开文字输入框、由本人处理未发草稿、打开 Skydive。应用重新签名后可能需要重新添加授权。 |
| `rules` 为 `false` | 按「首次授权」同步。确认 ChatGPT 设置当前没有被其他人编辑。 |
| 服务正常但没有收件 | 检查机器人可用范围、发送者是否为应用所有者、`bash service.sh status` 是否有 `im.message.receive_v1` 消费者。其他用户和群默认不开放。 |
| 已收件却没回复 | 查看原消息、工作日志 ToDo 和 Skydive 是否在等待确认。人工核对结果后再恢复任务，避免重复操作。验收超时后重新运行第 6 步，使用新编号。 |

## 日常使用

- 工作台装在 `~/Applications/FeishuSkydive.app`，关闭窗口只会隐藏它。运行 `bash service.sh stop` 停止接收，`bash service.sh start` 恢复。已交给 Skydive 的工作需在 Skydive 中单独停止。
- 第一次安装默认只允许所有者。请在确认账号和数据边界后，再按[使用范围](docs/USAGE.md#使用范围)开放给同事。群聊里只有明确 @ 机器人才会提醒。
- [使用手册](docs/USAGE.md)涵盖升级、截图和附件、指令、记忆与聊天记录。仓库中的 `WORK_RULES.md` 是公共模板，实际使用的配置在本机运行目录。
