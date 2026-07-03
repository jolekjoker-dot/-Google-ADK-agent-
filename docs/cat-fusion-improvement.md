# CAT 与现有架构融合改进方案

> **前置阅读**：本文档基于两份材料——[现有上下文管理架构](./context-management-architecture.md) 和 [CAT 上下文压缩方案](./cat-context-as-a-tool.md)。建议先阅读这两份文档后再看本文档。

---

## 1. 融合总览

### 1.1 核心原则

```
自动兜底（现有架构 compress）  +  主动增强（CAT condense_context）  +  监督保护（MetaSupervisor）
         │                              │                                │
         ▼                              ▼                                ▼
   每轮必执行，保证下限          模型在里程碑自主归档，提高上限       监控压缩行为，防止漏压或滥压
```

### 1.2 两方案对应关系

| CAT 概念 | 现有架构对应 | 关系 |
|----------|------------|------|
| Q（固定片段） | `constraints` + System Prompt | 等价，现有架构多一层每轮重置注入 |
| M（长期记忆） | `PersistentNotes` | 结构不同——CAT 是自由文本，现有是结构化条目 |
| I（工作记忆） | `ActiveContext.summary` + `raw_trace` | 现有更精细——区分为压缩视图和原始记录 |
| `condense_context` 工具 | `compress()` + `extract()` | 触发方式不同——CAT 模型主动，现有代码自动 |
| Token 阈值兜底 | `precheck_context`（保险一） | 策略不同——CAT 注入提示，现有直接报错 |
| 无对应 | 9 种内容类型差异化压缩 | **现有架构独有** |
| 无对应 | `retrieve_snapshot` 原文检索 | **现有架构独有** |
| 无对应 | MetaSupervisor 双层监督 | **现有架构独有** |
| 无对应 | 熔断机制 | **现有架构独有** |

### 1.3 融合后组件交互全景

```
                         ┌──────────────────────────────────┐
                         │         Orchestrator              │
                         │        (纯代码，非 LLM)            │
                         └──┬────────┬──────────┬───────────┘
                            │        │          │
              ┌─────────────┘        │          └─────────────┐
              ▼                      ▼                        ▼
    ┌──────────────────┐  ┌──────────────────┐  ┌──────────────────────┐
    │  ContextManager   │  │   MainAgent      │  │   MetaSupervisor     │
    │  (每轮必执行)      │  │  (每轮必执行)     │  │  (条件执行)           │
    │                  │  │                 │  │                      │
    │ · compress()     │  │ · execute()     │  │ 硬规则层（零 token）:   │
    │ · extract()      │  │                 │  │  + 压缩行为监控 🆕     │
    │ · inject()       │  │ 内置工具:        │  │                      │
    │                  │  │ · 业务工具       │  │ 软判断层（轻量 LLM）:   │
    │ ─────────────────│  │ · retrieve_      │  │                      │
    │ 🆕 新增：         │  │   snapshot      │  │                      │
    │ · condense_      │  │ · condense_      │  │                      │
    │   context 拦截   │  │   context 🆕     │  │                      │
    └──────────────────┘  └──────────────────┘  └──────────────────────┘
```

---

## 2. 双触发压缩机制（最核心的融合点）

### 2.1 设计思路

现有架构的 `compress()` 每轮无条件执行是正确的底层基础设施——它保证了上下文永远不膨胀。但 CAT 的模型自主归档思想提供了一种"精准增强"的可能：**在关键节点上，让有全局认知的模型主动写出更高质量的摘要**。

两者不是替代关系，而是**分层协作**：

```
┌─────────────────────────────────────────────────────────────┐
│                     压缩分层架构                              │
│                                                             │
│  ┌─────────────────────────────────────────────────────┐    │
│  │  基础设施层: compress() 每轮必执行                     │    │
│  │  · 维护 ActiveContext (≤ 500 token)                  │    │
│  │  · 9 种内容类型差异化压缩                             │    │
│  │  · 自动保存外部快照                                   │    │
│  │  · 保证下限：上下文永不膨胀                           │    │
│  └─────────────────────────────────────────────────────┘    │
│                            +                                 │
│  ┌─────────────────────────────────────────────────────┐    │
│  │  增强层: condense_context 工具（模型主动调用）🆕        │    │
│  │  · 在阶段性里程碑时模型主动归档                        │    │
│  │  · 增强 PersistentNotes 的质量和深度                  │    │
│  │  · 捕获 compress() 可能遗漏的语义判断                  │    │
│  │  · 提高上限：关键经验被更精准地捕获                    │    │
│  └─────────────────────────────────────────────────────┘    │
│                            +                                 │
│  ┌─────────────────────────────────────────────────────┐    │
│  │  安全网: MetaSupervisor 压缩行为监控 🆕                │    │
│  │  · 检测模型是否该压但没压                             │    │
│  │  · 检测模型是否压了但质量可疑                          │    │
│  │  · 发现异常 → 注入提示或升级                          │    │
│  └─────────────────────────────────────────────────────┘    │
└─────────────────────────────────────────────────────────────┘
```

### 2.2 两层分工对照

| 维度 | compress()（基础层） | condense_context（增强层） |
|------|:---:|:---:|
| **触发者** | Orchestrator 代码 | MainAgent 模型自主 |
| **触发频率** | 每轮必执 | 按需（阶段性里程碑） |
| **处理对象** | 当前轮的 raw_trace | 自上次归档以来的所有变化 |
| **输出存放** | ActiveContext（内存，用完即弃） | PersistentNotes（文件，跨轮累积） |
| **输出大小** | ≤ 500 token | 无严格限制，建议 ≤ 300 token |
| **压缩 LLM** | 专用压缩 LLM（非主 LLM） | 主 LLM 自身（撰写摘要） |
| **内容策略** | 规则预处理器 + 9 种类型差异化 | 模型自主判断 + content_type 标注 |
| **失败代价** | 低——下轮重新压缩 | 中——错误归档污染 PersistentNotes |
| **监督方式** | 规则预处理器兜底 | MetaSupervisor 新增监控规则 |

### 2.3 什么情况下模型该调用 condense_context

```
✅ 应该调用:
  · 一个子任务完成（如"数据库连接配置完毕"）
  · 刚解决了一个棘手 bug（需要归档失败教训）
  · 发现了一个重要的环境约束（如"API 限流 100次/分钟"）
  · 策略转向（"放弃方案 A，改用方案 B"）——需要记录转向原因
  · 对话已超过 15 轮且没有发生过主动归档

❌ 不应该调用:
  · 正常的逐轮推理（compress() 已经在每轮处理）
  · 刚调用完不到 3 轮（避免过度归档）
  · 当前轮本身就是 condense_context 的后续（Tool Response 刚返回）
```

---

## 3. CAT 参数 + 现有内容分类体系的结合

### 3.1 增强版 condense_context JSON Schema

在原 CAT 三个参数的基础上，融入现有架构的内容类型分类能力：

```json
{
  "name": "condense_context",
  "description": "当完成阶段性里程碑、发现关键约束、或需要永久归档失败教训时调用。这会增强你的长期记忆，但不会替代每轮自动进行的常规压缩。",
  "parameters": {
    "type": "object",
    "properties": {
      "content_type": {
        "type": "string",
        "enum": [
          "milestone_completion",
          "error_resolution",
          "strategy_pivot",
          "constraint_discovery",
          "key_decision",
          "environment_setup"
        ],
        "description": "本次归档的内容类型，帮助系统采用合适的存储策略。"
      },
      "summary_of_completed_subtask": {
        "type": "string",
        "description": "简要总结从上一次归档到现在，完成了什么（聚焦于'做完了什么'而非'做了什么'）。"
      },
      "current_system_status": {
        "type": "string",
        "description": "当前系统的最新核心状态、关键变量、生效的配置。写出让未来的你能快速恢复上下文的关键信息。"
      },
      "failed_attempts_and_lessons": {
        "type": "string",
        "description": "踩了哪些坑，哪些方法尝试后失败了，原因是什么。如果再来一次，什么是可以跳过的。"
      },
      "key_files_modified": {
        "type": "array",
        "items": { "type": "string" },
        "description": "这个阶段修改或创建的关键文件列表及改动性质。"
      }
    },
    "required": [
      "content_type",
      "summary_of_completed_subtask",
      "current_system_status",
      "failed_attempts_and_lessons"
    ]
  }
}
```

### 3.2 content_type 与存储策略的对应关系

不同的 `content_type` 在存入 PersistentNotes 时采用不同的结构化格式：

| content_type | PersistentNotes 格式 | 优先级 | 压缩策略偏好 |
|---|---|---|---|
| `error_resolution` | `[Turn N] 🐛 错误解决: {summary} \| 原因: {lessons}` | **最高** | 完整保留，其他类型可精简但此类不可 |
| `strategy_pivot` | `[Turn N] 🔄 策略转向: 从 X → Y \| 原因: {lessons}` | **最高** | 完整保留 |
| `constraint_discovery` | `[Turn N] ⚠️ 约束发现: {summary} \| 影响: {status}` | 高 | 完整保留 |
| `key_decision` | `[Turn N] 📋 关键决策: {summary} \| 理由: {lessons}` | 高 | 保留决策和理由，可精简上下文 |
| `milestone_completion` | `[Turn N] ✅ 里程碑: {summary} \| 产物: {key_files}` | 中 | 保留结论，过程可精简 |
| `environment_setup` | `[Turn N] 🔧 环境配置: {status} \| 文件: {key_files}` | 中 | 保留最终配置状态，过程可丢弃 |

### 3.3 与现有 9 种内容分类的关系

现有架构的 9 种内容类型是**压缩输入端的分类**（决定怎么压），`content_type` 是**归档端的分类**（决定怎么存）：

```
现有 compress() 输入端:              CAT condense_context 归档端:
┌──────────────────────┐            ┌──────────────────────────┐
│ 用户指令 → 不压缩     │            │                          │
│ LLM 推理 → 只留结论   │  ──模型──▶ │ milestone_completion     │
│ 工具调用 → 压缩参数   │  自主判断  │ error_resolution         │
│ 结构化返回 → 统计摘要 │  该归档   │ strategy_pivot           │
│ 非结构化返回 → 事件链 │  什么    │ constraint_discovery     │
│ 代码/脚本 → 只标记   │            │ key_decision             │
│ 错误信息 → 完整保留   │            │ environment_setup        │
│ 关键决策 → 双重提取   │            │                          │
│ 噪声 → 直接丢弃       │            │                          │
└──────────────────────┘            └──────────────────────────┘
   输入→输出的工程规则                  模型对输出质量的语义判断
```

---

## 4. 三段式记忆映射到三层模型

### 4.1 映射关系

```
CAT 三段式              现有三层模型              融合后
────────────────────────────────────────────────────────────
Q (固定片段)      →     constraints              → 统一为 Q 层
                 →     System Prompt             · 含系统提示词
                                                   · 含每轮重置注入的关键约束
                                                   · 含用户任务终极目标

M (长期记忆)      →     PersistentNotes           → 统一为 M 层
                                                   · 自动提取条目（extract）
                                                   · 模型主动归档（condense_context）🆕
                                                   · 结构增强为多字段 🆕

I (工作记忆)      →     ActiveContext.summary     → 统一为 I 层
                 →     raw_trace                 · I_compressed: 当前 ActiveContext（≤500 token）
                                                   · I_raw: 最近 k 轮原始消息

(无对应)          →     外部快照                   → 快照层（现有架构独有优势）
                                                   · 完整原文存储
                                                   · 按 retrieve_snapshot 检索
```

### 4.2 融合后实际发送给 MainAgent 的消息结构

```python
messages = [
    # ═══ Q 层：固定片段 ═══
    {"role": "system", "content": system_prompt},          # 原始系统提示词
    {"role": "system", "content": active_constraints},     # 每轮重置注入的关键约束
    {"role": "system", "content": task_goal},              # 用户最初的任务目标

    # ═══ M 层：长期记忆 = PersistentNotes ═══
    {"role": "system", "content": format_persistent_notes(persistent_notes)},
    # PersistentNotes 内部混合了自动提取条目和模型主动归档条目

    # ═══ I 层：工作记忆 = ActiveContext ═══
    {"role": "system", "content": format_active_context(active_context)},
    # 包含: task_status, facts, strategy, next_actions, summary, snapshot_ref

    # ═══ I 层（原始）：最近 k 轮原始消息 ═══
    *raw_trace_last_k_turns,
]
```

### 4.3 PersistentNotes 结构增强

融合前（现有架构）：

```
[Turn 1] 决策: 选择用 Tool A 查询数据
[Turn 2] 发现: Tool A 返回格式需要预处理
[Turn 3] 决策: 采用方案 X 处理异常情况
```

融合后——CAT 模型主动归档的条目结构更丰富：

```
[Turn 1] 决策: 选择用 Tool A 查询数据                    ← extract() 自动提取
[Turn 2] 发现: Tool A 返回格式需要预处理                  ← extract() 自动提取
[Turn 5] 🐛 错误解决: 修复了 Tool A 连接超时问题          ← condense_context 主动归档
         | 原因: 防火墙未放开 3306 端口
         | 教训: 应在配置阶段先验证端口可达性
         | 文件: config/db.yaml（修改了连接超时参数）
[Turn 8] 🔄 策略转向: 从直接全量迁移 → 分批迁移          ← condense_context 主动归档
         | 原因: 全量迁移导致锁表 3 分钟，影响线上服务
         | 新策略: 每批 500 条，间隙 1 秒
         | 约束发现: 生产环境表有持续写入，不能长时间锁表
```

---

## 5. 模型自主归档通道设计

### 5.1 两条归档通道的分工

```
          每一轮执行完成后
                 │
    ┌────────────┴────────────┐
    ▼                         ▼
extract()                   condense_context
(自动，每轮必执行)           (模型主动，按需调用)
    │                         │
    ▼                         ▼
常规决策点                  深度归档
· 状态变更                  · 失败教训
· 文件修改                  · 策略转向原因
· 工具调用结果摘要          · 环境约束发现
· 简单的"发现了什么"        · 复杂的"为什么这样做"
    │                         │
    └──────────┬──────────────┘
               ▼
         PersistentNotes
    (合并，去重，按优先级排序)
```

### 5.2 两条通道各自擅长捕获的内容

| 内容类型 | extract() 自动提取 | condense_context 模型归档 | 说明 |
|----------|:---:|:---:|------|
| "查询返回了 1000 条记录" | ✅ | — | 统计摘要，自动处理 |
| "使用了 database_query 工具" | ✅ | — | 工具调用记录，自动处理 |
| "防火墙端口未放开导致连接失败" | — | ✅ | 需要语义判断根因 |
| "决定采用分批策略而非全量" | ✅ | ✅ | 自动提取到决策，模型补充原因 |
| "该 API 限流 100次/分钟" | — | ✅ | 约束发现需全局视角 |
| "方案 X 不兼容 Python 3.13" | — | ✅ | 兼容性发现需总结判断 |

### 5.3 合并策略

```python
def merge_into_persistent_notes(
    auto_extracted: List[NoteEntry],      # extract() 的输出
    model_archived: List[NoteEntry],      # condense_context 的输出
    existing_notes: PersistentNotes
) -> PersistentNotes:
    """
    将两条通道的笔记合并到 PersistentNotes。
    原则：
      1. 模型归档条目优先级高于自动提取条目
      2. 如果模型归档条目覆盖了同一主题，自动提取条目可降级（标记为 superseded）
      3. 不同主题的条目都保留
    """
    for entry in auto_extracted:
        # 检查是否被模型归档条目覆盖
        superseded = any(
            model_entry.covers_same_topic(entry)
            for model_entry in model_archived
        )
        if superseded:
            entry.metadata["superseded_by"] = "condense_context"
            entry.metadata["priority"] = "low"
        existing_notes.append(entry)

    for entry in model_archived:
        entry.metadata["source"] = "condense_context"  # 标记来源
        entry.metadata["priority"] = "high"            # 模型归档条目默认高优先级
        existing_notes.append(entry)

    return existing_notes
```

---

## 6. 兜底机制的融合升级

### 6.1 三级响应

融合现有 `precheck_context` 和 CAT 阈值提示，形成三级响应：

```
┌──────────────────────────────────────────────────────────────┐
│  Token 用量监控（Orchestrator 每轮 precheck 执行）             │
│                                                              │
│  Token 用量 < 50% 窗口 → 🟢 正常，不干预                       │
│                                                              │
│  Token 用量 50%~70% → 🟡 一级（轻量提示）                      │
│    注入: "[系统提示] 当前上下文使用率接近 {N}%，                │
│            如完成阶段性里程碑，可调用 condense_context 整理。"    │
│                                                              │
│  Token 用量 70%~90% → 🟠 二级（建议压缩）                      │
│    注入: "[系统提示] 工作记忆已接近上限 ({N}%)，                │
│            请优先调用 condense_context 后再继续。"              │
│    同时: MetaSupervisor 标记本轮为"压缩建议轮"                  │
│                                                              │
│  Token 用量 > 90% → 🔴 三级（硬拦截）                          │
│    不调用 MainAgent，直接返回用户:                              │
│    "当前任务上下文已超过窗口限制的 90%，                        │
│     请考虑拆分任务或清理不必要的上下文。"                        │
│    等效于现有 precheck_context 的报错逻辑                       │
└──────────────────────────────────────────────────────────────┘
```

### 6.2 对比

| 维度 | 原始 CAT | 现有 precheck_context | 融合后 |
|------|:---:|:---:|:---:|
| 阈值数量 | 1 个（30k） | 1 个（80% 窗口） | 3 级（50% / 70% / 90%） |
| 超过阈值动作 | 注入提示 | 直接报错 | 分级响应：提示 → 建议 → 拦截 |
| 是否区分压缩状态 | 有（检查是否已调用） | 无 | 有（继承 CAT） |
| Token 消耗 | 低 | 零（纯计算） | 零（纯计算） |

---

## 7. MetaSupervisor 对压缩的监控增强

### 7.1 新增压缩监控规则

在 MetaSupervisor 的**硬规则层**（零 token 消耗）中新增以下检测：

| 检测条件 | 信号 | 说明 |
|----------|------|------|
| 距上次 `condense_context` 调用 > 15 轮 | `CONTINUE` | 提示"建议调用 condense_context 整理记忆" |
| 连续 3 轮出现同类错误，但无归档记录 | `CONTINUE` | 提示"建议记录重复出现的失败经验" |
| `condense_context` 调用频率 > 每 3 轮 1 次 | `CONTINUE` | 提示"归档过于频繁，请仅在里程碑节点归档" |
| 同一 `content_type: error_resolution` 的条目 ≥ 3 条 | `PIVOT` | 说明错误频发，可能需要策略转向 |
| `condense_context` 的 `summary` 字段为空或过短 | `CONTINUE` | 提示"摘要过于简略，请提供更多细节" |

### 7.2 对应的 MetaSignal 映射

```
检测条件                          → MetaSignal
─────────────────────────────────────────────
长时间未归档（> 15 轮）           → CONTINUE(correction_hint="建议整理记忆")
重复错误未归档                    → CONTINUE(correction_hint="建议记录失败经验")
归档过频（< 3 轮间隔）            → CONTINUE(correction_hint="归档过频，请精简")
同类错误 ≥ 3 条                   → PIVOT(new_strategy="当前路径错误频发，建议重新评估方案")
摘要过于简略                      → CONTINUE(correction_hint="请提供更详细的归档内容")
```

### 7.3 与现有监控规则的关系

```
MetaSupervisor 硬规则层
├── 原有规则（不变）
│   ├── tool_call_failed > retry_limit   → ROLLBACK
│   ├── is_empty_response                → CONTINUE
│   ├── loop_detected                    → PIVOT
│   ├── output_truncated                 → CONTINUE
│   └── token_usage > threshold          → CONTINUE
│
└── 🆕 新增压缩监控规则
    ├── no_condense_for_n_turns(15)      → CONTINUE
    ├── repeated_error_no_archive        → CONTINUE
    ├── archive_too_frequent             → CONTINUE
    ├── same_error_type_count(≥3)        → PIVOT
    └── archive_summary_too_short        → CONTINUE
```

---

## 8. 融合后端到端执行循环（修订版）

在原执行循环中标注 CAT 增强的注入位置（🆕）：

```
while not terminated:

    # ═══ 第 0 步：Token 预检查（新增分级逻辑）🆕 ═══
    pressure_level = orchestrator.check_context_pressure(
        system_prompt, skill_content, user_message, messages
    )
    if pressure_level == 3:  # > 90% 窗口
        return error_to_user(...)   # 硬拦截
    elif pressure_level >= 1:       # 50%~90%
        inject_pressure_hint(messages, pressure_level)
        # 一级：轻量提示；二级：强建议


    # ═══ 第 1 步：压缩层（每轮必执行）═══
    active_context = context_manager.compress(
        raw_trace=current_turn_messages,
        persistent_notes=notes,
        active_constraints=constraints,
        last_signal=last_meta_signal,
        snapshot_ref=snapshot_id
    )


    # ═══ 第 2 步：执行层（每轮必执行）═══
    # 检查上一轮是否有 condense_context 的 Tool Response 待注入 🆕
    if pending_condense_result:
        inject_tool_response(messages, pending_condense_result)

    step_output = main_agent.execute(active_context)
    # MainAgent 可能调用了 condense_context 工具


    # ═══ 第 2a 步：拦截 condense_context 调用 🆕 ═══
    if step_output.contains_tool_call("condense_context"):
        # 提取模型填写的参数
        tool_args = step_output.get_tool_call("condense_context")

        # 组装长期记忆增量
        memory_increment = format_memory_entry(
            content_type=tool_args["content_type"],
            summary=tool_args["summary_of_completed_subtask"],
            status=tool_args["current_system_status"],
            lessons=tool_args["failed_attempts_and_lessons"],
            files=tool_args.get("key_files_modified", []),
            turn=current_turn
        )

        # 更新 M 层
        update_persistent_notes(notes, memory_increment)
        # 注意：这里只更新 notes 对象，不裁剪 raw_trace
        # 裁剪由 compress() 在下一轮自动处理

        # 准备 Tool Response
        pending_condense_result = {
            "tool_call_id": step_output.tool_call_id,
            "content": "上下文归档成功。该阶段总结已存入长期记忆。请继续下一步任务。"
        }


    # ═══ 第 3 步：提取持久记忆（每轮必执行）═══
    auto_notes = context_manager.extract(
        step_output=step_output,
        existing_notes=persistent_notes
    )

    # 合并自动提取 + 模型主动归档 🆕
    persistent_notes = merge_auto_and_manual_notes(
        auto_extracted=auto_notes,
        model_archived=pending_model_archives,
        existing=persistent_notes
    )


    # ═══ 第 4 步：监督层（条件执行）═══
    meta_signal = meta_supervisor.evaluate(
        step_output=step_output,
        # 🆕 新增参数：
        last_condense_turn=last_condense_context_turn,   # 上次归档轮次
        repeated_error_count=repeated_error_tracker,     # 同类错误计数
        archive_frequency=calc_archive_frequency(notes)  # 归档频率
    )
    # 硬规则层包含原有规则 + 新增压缩监控规则

    if meta_signal is not null:
        orchestrator.handle_signal(meta_signal)


    # ═══ 第 5 步：熔断检查 ═══
    if intervention_counter >= threshold:
        escalate_to_human()
        break


    # 进入下一轮
    current_turn += 1
```

---

## 9. 融合前后能力对比

| 维度 | 现有架构 | CAT 原版 | 融合方案 |
|------|:---:|:---:|:---:|
| **压缩确定性** | ✅ 每轮自动，不失灵 | ⚠️ 依赖模型主动性 | ✅ 自动兜底 + 主动增强 |
| **压缩质量** | 专用压缩 LLM，稳定 | 模型有全局认知 | ✅ 两者互补 |
| **失败教训捕获** | extract() 自动提取 | 模型主动归档 | ✅ 双通道 |
| **内容分类** | ✅ 9 种类型精细策略 | ❌ 无 | ✅ 现有体系 + content_type 标注 |
| **原文保障** | ✅ 快照 + retrieve_snapshot | ❌ 无 | ✅ 保留现有机制 |
| **监督保护** | ✅ 双层（硬规则 + 软 LLM） | ❌ 无 | ✅ 保留 + 新增压缩监控 |
| **熔断机制** | ✅ | ❌ | ✅ 保留 |
| **Token 超限处理** | 单级硬拦截 | 单级提示注入 | ✅ 三级分级响应 |
| **模型自主性** | 被动接收压缩结果 | ✅ 主动管理记忆 | ✅ 可选自主归档 |
| **记忆结构** | 结构化条目 | 自由文本 | ✅ 结构化 + content_type 驱动 |
| **压缩粒度** | 每轮细粒度 | 阶段性粗粒度 | ✅ 两种粒度并存 |
| **路由控制** | ✅ 枚举信号 | ❌ 无 | ✅ 保留 |
| **实施复杂度** | 高 | 低 | 在现有基础上增加约 30% 代码量 |

---

## 10. 实施建议

### 10.1 实施顺序

按现有 4 阶段路径，将 CAT 增强点嵌入：

```
阶段 1（现有）: compress() + extract() + PersistentNotes + 快照存储
   └── 🆕 同步加入 condense_context 工具注册 + 拦截逻辑

阶段 2（现有）: MetaSupervisor 硬规则层
   └── 🆕 同步加入压缩监控规则（7.1 节）

阶段 3（现有）: MetaSupervisor 软 LLM 层 + 熔断
   └── 🆕 软判断层加入"压缩质量可疑"的判断

阶段 4（现有）: 全面测试与调参
   └── 🆕 增加 condense_context 调用率、归档质量、误报率等指标
```

### 10.2 新增代码量估算

| 模块 | 新增内容 | 预估代码量 |
|------|---------|:---:|
| Orchestrator | check_context_pressure 三级逻辑 | ~40 行 |
| ContextManager | condense_context 拦截 + 格式化 | ~60 行 |
| ContextManager | merge_auto_and_manual_notes | ~50 行 |
| MainAgent | condense_context 工具注册 | ~30 行 |
| MetaSupervisor | 5 条压缩监控规则 | ~50 行 |
| PersistentNotes | 结构化格式增强 | ~30 行 |
| System Prompt | 记忆管理守则 | ~40 行 |
| **合计** | | **~300 行** |
