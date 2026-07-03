## Why

当前项目使用 `InMemorySessionService`，所有对话历史只存进程内存，重启即丢失。无法回顾历史、无法恢复会话、无法用历史数据做 fine-tune 或分析。作为上下文系统的第一步，先将每次 turn 持久化到 JSON 文件，为后续功能（窗口限制、压缩摘要、多轮恢复等）打好基础。

## What Changes

- 新建 `src/logger.py`，实现 `TurnLogger` 类，负责会话管理和 turn 写入
- 在 `run.py` 的每个 turn 结束后调用 `TurnLogger.save_turn()`
- 生成 `conversations/` 目录结构：`index.json` + `sessions/<id>/turn_NNN.json`
- 每个 turn 文件采用 OpenAI messages 格式
- 零新依赖，仅用标准库 `json` + `pathlib`

## Capabilities

### New Capabilities

- `conversation-persistence`: 对话持久化——将每次交互 turn 以 OpenAI 格式保存到 JSON 文件，支持会话索引、历史查询和恢复

### Modified Capabilities

（无——此为全新能力）

## Impact

- **新增文件**: `src/logger.py`
- **修改文件**: `run.py`（在 turn 循环结束后插入一行保存调用）
- **新增目录**: `conversations/`（自动创建，gitignore 自行决定）
- **无 API 变更、无依赖变更**
