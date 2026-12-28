# ol-zcode-title

让 ZCode 的会话标题跟上你正在做的事情。每轮对话结束后，自动参考最近几轮内容，维护稳定的 **「类别 emoji + 对象｜目标」** 标题，话题再多也更容易找回。

## 一眼看出正在做什么

| 原来的标题 | 更容易找回的标题 |
| --- | --- |
| 回应中文问候 | 🧩 邮箱验证码｜过期排查 |
| 确认注册功能 | 🧩 支付回调｜重复发货修复 |
| 讨论视频标题 | 🎬 图像模型评测｜视频策划 |
| 继续修改 | 🎨 登录表单｜布局优化 |

统一采用 **「类别 emoji + 对象｜目标」**，先找对象，再看正在做什么。

- **对象在前**：把“登录表单”“支付回调”等辨识词放到前面，默认省略外层已有的项目名。
- **类别固定**：🎬 内容制作、🧩 工具开发、🔎 对比调研、🎨 页面设计、📝 方法整理、📅 日程安排、⚙️ 环境配置、💬 一般讨论。同一个视频进入修改阶段，也不会因此换成开发图标。
- **名称稳定**：准确的对象名称尽量不变；旧标题整理一次，之后只在工作目标实质变化时更新；“继续”“推送”不会取代主线。
- **不打断对话**：独立的轻量模型在后台命名，不往原对话里添加消息。
- **跟随你的语言**：根据最近几轮用户消息的主要语言命名，保留产品名；偶尔一句外语不会让标题来回切换。例如：`🧩 Email verification｜Fix expiry`。
- **由你控制**：可以预览新标题、固定喜欢的名称，也可以随时暂停或恢复自动命名。

## 安装

依赖：ZCode Desktop（已实测 0.18.4）与 ZCode 自带的 `zcode-python`（Windows）或系统 `python3`（macOS / Linux）。命名复用本机 magpie 网关，**不需要额外 API Key**。

### 方式一：本地插件市场（推荐）

```bash
git clone https://github.com/onlyleeCode/ol-zcode-title.git
```

然后在 ZCode 中：

1. 打开 **设置 → 插件管理 → 插件市场 → 添加**，粘贴仓库根目录（包含 `marketplace.json` 的那一层）。
2. 进入 **个人 → ol-zcode-title-market → ol-zcode-title → 安装**。
3. 新开一个会话，正常聊天即可。

### 方式二：直接放入插件目录

```bash
git clone https://github.com/onlyleeCode/ol-zcode-title.git "$HOME/.zcode/cli/plugins/ol-zcode-title"
```

重启 ZCode 后，在 **设置 → 插件管理** 中确认插件已启用。

## 日常怎么用

直接对 ZCode 说：

- “预览这个话题的新标题。”
- “固定这个话题的标题。”
- “暂停自动命名。” / “恢复自动命名。”
- “看看命名模型用了多少。”
- “把命名模型换成 xxx。”

也可以在终端运行 Skill 里的入口：

```bash
python3 skills/oil-zcode-title/scripts/run.py doctor
python3 skills/oil-zcode-title/scripts/run.py status
python3 skills/oil-zcode-title/scripts/run.py rename
python3 skills/oil-zcode-title/scripts/run.py rename --apply
python3 skills/oil-zcode-title/scripts/run.py lock
python3 skills/oil-zcode-title/scripts/run.py unlock
python3 skills/oil-zcode-title/scripts/run.py pause
python3 skills/oil-zcode-title/scripts/run.py resume
python3 skills/oil-zcode-title/scripts/run.py usage
python3 skills/oil-zcode-title/scripts/run.py configure --model workbuddy/deepseek-v4.1-flash
```

## 工作原理

1. 每轮对话结束，ZCode 触发插件的 `Stop` Hook，执行 `scripts/oil_zcode_title.py hook`。
2. 从 `~/.zcode/cli/db/db.sqlite` 读取最近 6 轮**真实用户消息**，过滤掉运行时注入、模型提示、插件引用等 `model-only` 内容。
3. 调用本机 magpie 网关 `http://127.0.0.1:3425/v1/chat/completions`，用轻量模型生成候选标题。
4. 校验格式（恰好一个全角「｜」、最长 48 字符、单个 emoji）后，**条件写回** `session.title`：只覆盖 `first_input` / `generated`，绝不覆盖手动标题。
5. 默认 `applyMode=agent`：Hook 返回 `decision=block`，让当前 Agent 调用内置 `RenameSession` 工具，侧边栏**立即刷新**；随后同一轮不会再重复触发。

### 为什么需要 RenameSession

ZCode 的侧边栏标题由应用内存中的会话元数据驱动，直接改 SQLite 只会持久化，界面要等会话重新加载才刷新。`RenameSession` 是唯一能即时同步界面的官方通道，所以默认让 Agent 在标题变化时调用一次。若你希望完全静默、只写库，把 `applyMode` 设为 `db`。

## 配置

配置文件位于插件数据目录（默认 `~/.zcode/cli/plugins/data/oil-zcode-title/config.json`）：

| 字段 | 默认值 | 说明 |
| --- | --- | --- |
| `enabled` | `true` | 是否启用 |
| `paused` | `false` | 全局暂停 |
| `endpoint` | `http://127.0.0.1:3425/v1/chat/completions` | 本机模型网关 |
| `model` | `workbuddy/deepseek-v4.1-flash` | 命名模型 |
| `timeoutMs` | `15000` | 单次命名超时 |
| `applyMode` | `agent` | `agent` 即时刷新侧边栏；`db` 只写库 |
| `fallback` | `keep` | 模型失败时 `keep` 或 `heuristic` |
| `maxTurns` | `6` | 参考最近几轮用户消息 |
| `recentTitles` | `20` | 传入同项目已有标题，避免重名 |
| `maxTitleChars` | `48` | 标题上限 |

修改模型或写回方式：

```bash
python3 skills/oil-zcode-title/scripts/run.py configure --model <模型ID>
python3 skills/oil-zcode-title/scripts/run.py configure --apply-mode db
```

## 数据与隐私

- 只把最近 6 轮用户消息摘录发送到**本机** magpie 网关，不经过第三方服务器。
- 本地数据在 `~/.zcode/cli/plugins/data/oil-zcode-title/`：`config.json`、`locks.json`、`titles.json`、`usage.json`、`pending/`。
- 只影响安装后的新对话轮次，不会批量重命名历史会话。
- 手动改过标题的会话会自动锁定，除非执行 `unlock`。

## 开发

```bash
python3 -m unittest discover -s tests -v
```

目录结构：

```text
ol-zcode-title/
├── .zcode-plugin/plugin.json   # ZCode 插件清单
├── hooks/hooks.json            # Stop Hook
├── scripts/
│   ├── oil_zcode_title.py      # Hook 与 CLI 入口
│   ├── zcode_db.py             # 读取会话、条件写回标题
│   ├── namer.py                # 调用模型、校验标题
│   ├── policy.py               # 跳过规则
│   ├── store.py                # 配置、锁定、用量
│   └── prompts/naming.md       # 命名提示词
├── skills/oil-zcode-title/     # Skill 与 run.py 入口
├── tests/                      # 标准库 unittest
└── marketplace.json            # 本地插件市场
```

## 兼容性

- Windows：ZCode Desktop 0.18.4 实测。
- macOS / Linux：代码兼容，桌面端未逐项实测。
- 需要 `zcode-python`、`python3`、`python` 或 `py -3` 之一；Hook 会按顺序尝试。

## License

MIT
