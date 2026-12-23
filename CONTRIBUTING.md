# Your first contribution · 首次参与

[Pick a starter task](https://github.com/octer-ai/skydive_worker/labels/good%20first%20issue) · [Try the two-chat demo](https://octer-ai.github.io/skydive_worker/?start=handoff&lang=en) · [中文指南](#首次贡献)

You can check how a monthly reminder moves through February or spot a confusing instruction without connecting a chat account. The browser demo uses sample conversations. The tests below use local fixtures and send no messages.

## Run a small check

With Git and Python 3 with SQLite (tested on Python 3.9.6), run these commands from a fresh directory. If you have a fork, clone that instead.

```sh
git clone --depth 1 --single-branch https://github.com/octer-ai/skydive_worker.git
cd skydive_worker
python3 -B -m unittest -v test_language test_schedules
```

| If you want to check… | Start here | Look for |
| --- | --- | --- |
| A date or reminder | [test_schedules.py](test_schedules.py) | `ScheduleTests` uses a temporary database. Advance the clock with `self.tick()`. |
| A button name | [test_language.py](test_language.py) | Compare [English labels](desk.en.json) with [Skydive's instructions](WORK_RULES.en.md). |
| A confusing step | [English setup](INSTALL.en.md) and [Chinese usage](docs/USAGE.md) | Describe what someone sees and what they should do next. |

For a live end-to-end test, follow the [installation guide](INSTALL.en.md). The offline checks alone cannot verify delivery to a real chat.

## Send a change

1. Check the issue for work in progress. Share your plan or ask a question there in English or Chinese.
2. Work on a branch in your fork. Keep the change focused and use fictional examples. Keep chat logs, credentials, local databases and personal screenshots out of GitHub.
3. Open a pull request against `octer-ai/skydive_worker` on `main`. Link the issue, describe the difference and list the checks you ran. For a docs edit, a before/after example is enough.

## 首次贡献

[选一个新手任务](https://github.com/octer-ai/skydive_worker/labels/good%20first%20issue) · [用示例会话体验一次改需求](https://octer-ai.github.io/skydive_worker/?start=handoff&lang=zh)

先看任务下面有没有人接手，再用中文或英文留言说明思路，遇到问题也可以直接问。上面的三行命令只需 Git 和带 SQLite 的 Python 3，无需登录飞书、安装工作台或授权桌面操作。它们不会发送消息，也不能验证真实投递。

日程测试从 [test_schedules.py](test_schedules.py) 的模拟时钟入手。核对按钮名称可以看 [test_language.py](test_language.py)。改文档时请对照[中文用法](docs/USAGE.md)和[英文指南](INSTALL.en.md)，写清用户看到了什么、下一步怎么做。

在自己的 Fork 里新建分支，每次只改一件事。向本仓库的 `main` 提交 PR，关联任务并说明验证结果。文档改动可以给出修改前后的例子。请用虚构数据，别上传聊天记录、凭证、本地数据库或私人截图。
