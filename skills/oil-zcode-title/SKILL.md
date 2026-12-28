---
name: oil-zcode-title
description: 管理 ZCode 会话的后台自动命名：检查运行状态与 Hook、预览或应用会话标题、固定/解锁标题、暂停/恢复自动命名、查看模型用量与切换内置模型。当用户要求管理 ZCode 会话标题或配置本插件时使用；不用于文章标题、视频标题或文件重命名，也不在普通对话结束时由主 Agent 主动调用。
license: MIT
---

# oil-zcode-title

管理 ZCode 会话的后台自动命名。自动命名由插件根目录的 `Stop` Hook 在后台执行；主对话只响应用户明确提出的检查、预览、固定、暂停或切换模型请求。

## 定位入口

执行本 Skill 内的 `scripts/run.py`，它会自动定位插件根目录的后台主程序，不依赖固定安装目录。下文 `<入口>` 表示该 `scripts/run.py` 的绝对路径。

默认会话 ID 自动读取环境变量 `$ZCODE_SESSION_ID`（或 `$CLAUDE_SESSION_ID`）；需要操作其他会话时显式传入 `--sid`，不猜测 ID。

## 常用操作

- 检查数据库、模型网关与数据目录：
  `python3 <入口> doctor`
- 查看配置、已跟踪会话数和最近 5 条命名记录：
  `python3 <入口> status`
- 查看独立模型调用用量统计：
  `python3 <入口> usage`
- 预览当前会话新标题（停在候选结果，不写入）：
  `python3 <入口> rename`
- 立即重命名当前会话并写回：
  `python3 <入口> rename --apply`
- 固定 / 解锁当前会话标题：
  `python3 <入口> lock`
  `python3 <入口> unlock`
- 暂停 / 恢复全局自动命名：
  `python3 <入口> pause`
  `python3 <入口> resume`
- 切换内置命名模型（默认 `workbuddy/deepseek-v4.1-flash`，复用本机 magpie 网关，无需额外 API Key）：
  `python3 <入口> configure --model <模型ID>`
- 切换写回方式（`agent` 即时刷新侧边栏，`db` 只写库）：
  `python3 <入口> configure --apply-mode agent`

## 应用标题（重要）

`rename --apply` 返回 `{"action":"apply","title":"..."}` 后，**必须紧接着调用内置的 `RenameSession` 工具**，把 `sessionId` 对应会话的标题设为返回的 `title`。直接写库只会持久化，侧边栏要等会话重新加载才刷新；调用 `RenameSession` 才会立即更新界面。

## 执行边界与返回状态

- `renamed`：新标题已写入 SQLite，并通过 `RenameSession` 同步到界面。
- `kept` / `skip`：当前标题准确、无实质变化，或命中纯确认、同轮跳过、子代理、已归档、已锁定、手动标题等规则。
- `locked` / `manual_title`：标题受保护（手工改名后自动锁定）。仅在用户明确要求恢复自动命名或覆盖手动标题时，才执行 `unlock` 后再试。
- `error`：数据库不可用或模型调用失败；Hook 始终返回 `{}`，不会阻断对话。
- `doctor` 通过不代表 `Stop` Hook 已真实触发；需在新对话结束后通过 `status` 查看最近命名记录确认。
