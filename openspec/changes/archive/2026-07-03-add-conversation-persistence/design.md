## Context

项目启动时使用 `InMemoryRunner`，内部创建 `InMemorySessionService` 管理会话。每次 turn 的 event 流经过 `run.py` 后即被丢弃。需要在不改动 ADK 框架和 agent.py 的前提下，在 `run.py` 层截获 event 流并持久化。

## Goals / Non-Goals

**Goals:**
- 每次 turn 结束后自动保存为 JSON 文件
- 支持多会话（每次启动为新会话）
- 当日志目录不存在时自动创建
- 零新依赖

**Non-Goals:**
- 不提供 session 恢复功能（留到后续 change）
- 不提供上下文压缩（留到后续 change）
- 不做数据库存储（保持文件最简单）

## Decisions

### Decision 1: 在 run.py 层收集 event，而非改 ADK 内部

**理由**: 侵入最小。`run.py` 已经是事件流的唯一消费者，在这里收集 + 持久化不影响任何 ADK 内部逻辑。

### Decision 2: 文件按 `YYYY-MM-DD/session_id/turn_NNN.json` 组织

```
conversations/
├── index.json
└── sessions/
    └── 2026-07-01-001/
        ├── meta.json
        ├── turn_001.json
        └── turn_002.json
```

**理由**: 按日期分组方便浏览，session_id 用日期前缀自动生成。

### Decision 3: turn 文件采用 OpenAI messages 格式

已完成方案讨论，详见对话历史。选用 OpenAI 格式而非 Anthropic 格式。

### Decision 4: run.py 改动最小化

仅在 `runner.run_async()` 循环结束后，多加一个 `logger.save_turn()` 调用。其余逻辑不动。

## Risks / Trade-offs

- **风险**: 大量对话可能产生大量小文件  
  → **缓解**: 每个 turn 一个文件是当前最简单的实现，后续可按需合并或改用 SQLite
- **取舍**: 文件存储 vs 数据库  
  → 选择文件：可读性好、零依赖、适合当前规模
