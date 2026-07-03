# 上下文管理架构：沉默监督 + COMPASS 工程化融合

## 设计原则

| 原则 | 来源 |
|------|------|
| 监督例外驱动（沉默优先） | 三支架构方案 |
| 压缩无条件每轮执行 | COMPASS 指令 |
| 双层记忆（ActiveContext + PersistentNotes） | COMPASS 指令 |
| 控制信号枚举化 + 代码路由 | COMPASS 指令 |
| 关键约束每轮重置注入 | COMPASS 指令 |
| 监督器单轮无状态 | 三支架构方案 |
| 熔断机制 | 三支架构方案 |
| 压缩保留原文引用 | 三支架构方案 |

---

## 组件模型

```
                         ┌─────────────────────┐
                         │    Orchestrator      │
                         │   (纯代码，非 LLM)    │
                         └──┬──────┬──────┬─────┘
                            │      │      │
              ┌─────────────┘      │      └─────────────┐
              ▼                    ▼                    ▼
    ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐
    │  ContextManager  │  │   MainAgent     │  │  MetaSupervisor │
    │  (每轮必执行)     │  │  (每轮必执行)    │  │  (条件执行)      │
    │                 │  │                │  │                 │
    │ · compress()    │  │ · execute()    │  │ · evaluate()    │
    │ · extract()     │  │                │  │   → 只在一轮     │
    │ · inject()      │  │ 输入:          │  │    结束时调用     │
    │                 │  │ ActiveContext  │  │    一次 API      │
    │ 输出:            │  │                │  │                 │
    │ ActiveContext   │  │ 输出:          │  │ 输出:            │
    │                 │  │ StepOutput     │  │ MetaSignal 或    │
    │                 │  │                │  │ null (静默)      │
    └─────────────────┘  └─────────────────┘  └────┬───────────┘
                                                   │
                                            ┌──────┴──────┐
                                            ▼              ▼
                                    ┌───────────┐  ┌───────────┐
                                    │ 静默 (常见) │  │ 介入 (少见) │
                                    │ 不产生信号  │  │ CONTINUE   │
                                    │            │  │ PIVOT      │
                                    │            │  │ ROLLBACK   │
                                    │            │  │ STOP       │
                                    └───────────┘  └───────────┘
```

---

## 执行循环

```
while not terminated:

    # ═══ 第 1 步：压缩层（每轮必执行）═══
    active_context = context_manager.compress(
        raw_trace=current_turn_messages,    # 当前轮的原始消息
        persistent_notes=notes,             # 长期笔记
        active_constraints=constraints,     # 永不丢失的关键约束
        last_signal=last_meta_signal,       # 上一轮的监督信号(可为空)
        snapshot_ref=snapshot_id            # 原文快照引用
    )
    # 输出: ActiveContext (结构化, ≤ 500 token)

    # ═══ 第 2 步：执行层（每轮必执行）═══
    step_output = main_agent.execute(active_context)
    # 输出: StepOutput { response, tool_calls, raw_messages }

    # ═══ 第 3 步：提取持久记忆（每轮必执行）═══
    persistent_notes = context_manager.extract(
        step_output=step_output,
        existing_notes=persistent_notes
    )
    # 只提取关键决策点，不存原始日志

    # ═══ 第 4 步：监督层（条件执行）═══
    meta_signal = meta_supervisor.evaluate(step_output)
    # 纯函数，只看当前轮的 step_output
    # 绝大多数情况返回 null（静默）

    if meta_signal is not null:
        # ═══ 第 4a 步：处理介入 ═══
        orchestrator.handle_signal(meta_signal)
        # CONTINUE  → 注入纠正提示到下一轮 active_context
        # PIVOT     → 修改执行策略，重置 active_context 中的战略要求
        # ROLLBACK  → 从快照恢复上下文，重新执行
        # STOP      → 终止循环，请求人工或结束任务

    # ═══ 第 5 步：熔断检查 ═══
    if intervention_counter >= threshold:
        escalate_to_human()
        break
```

---

## 组件详细设计

### 1. ContextManager（每轮必执行）

#### 接口定义

```
compress(
  raw_trace: List[Message],       # 当前轮的消息数组
  persistent_notes: PersistentNotes,  # 跨轮累积的决策笔记
  active_constraints: List[str],  # 从初始 System Prompt 提取的关键约束
  last_signal: MetaSignal | None, # 上一轮监督信号(若有)
  snapshot_ref: str | None        # 指向外部存储的原文快照 ID
) -> ActiveContext

extract(
  step_output: StepOutput,
  existing_notes: PersistentNotes
) -> PersistentNotes

inject(
  hint: str,
  raw_trace: List[Message]
) -> List[Message]
```

#### ActiveContext 结构

```
{
  task_status:     "进行中 | 等待验证 | 遇到阻碍",
  facts:           [已验证的事实列表],
  constraints:     [关键约束列表],           ← 每轮重置注入
  strategy:        "当前战略方向",
  next_actions:    [下一步待办],
  summary:         "最近操作摘要 (≤ 200 token)",
  snapshot_ref:    "指向完整上下文快照的 ID"   ← 保留原文引用
}
```

总大小 ≤ 500 token。

#### compress() 内部逻辑

**第 0 步（预处理器，非 LLM）**：检查 `raw_trace` 中各消息的大小，如果任一工具输出超过阈值（如 4000 token），先经规则预处理器截断/统计，原文完整存入快照。确保送入压缩 LLM 的数据不超过其上下文窗口。

**压缩 LLM 阶段**：
1. 将预处理后的 `raw_trace` 压缩为结构化摘要
2. 合并 `persistent_notes` 中的相关决策
3. 将 `active_constraints` 原样写入 `constraints` 字段
4. 保存完整 `raw_trace` 到外部存储，生成 `snapshot_ref`
5. 如果上一轮有监督介入信号，将其提示注入摘要中
6. 控制总输出 ≤ 500 token

#### ActiveContext 500 token 硬约束裁剪

compress() 输出若自然超过 500 token，按优先级裁减：

```
写入顺序（优先级从高到低）:

  Step 1: constraints（关键约束）           → 先写，不受裁剪
  Step 2: summary（最近 1-2 轮操作摘要）     → 写入
  Step 3: strategy + next_actions          → 写入
  Step 4: facts（已验证事实）               → 按新旧顺序写入，旧的先被裁
  Step 5: 计数检查 → if total > 500:
           从 facts 尾部逐条删除（最旧的），直到 ≤ 500
  Step 6: snapshot_ref                     → 永远写入（约 10 token）

极端情况: 仅 constraints + summary + strategy 就超过 500:
  → 缩减 summary 字数
  → 合并重复信息
  → strategy 从完整句子缩为关键词
  → 若仍不够，放弃本轮 facts，仅保留 snapshot_ref 供检索
```

#### 内容分类与差异化压缩策略

compress() 不是统一操作。不同类型的内容如果塞进同一个压缩器，输出质量会严重下降。实际按以下分类分流处理：

##### 内容类型总览

| 类型 | 典型样貌 | 例子 |
|------|----------|------|
| **用户指令** | 自然语言，高密度意图 | "帮我分析这份数据，找出异常值，用表格输出" |
| **LLM 推理** | 自然语言，中间分析过程 | "让我先查看数据结构...发现列 B 有缺失值..." |
| **工具调用信息** | 结构化 | 调了什么工具、传了什么参数 |
| **结构化工具返回** | JSON / 表格 / 列表 | `{"rows": 1200, "columns": ["name", "amount",...]}` |
| **非结构化工具返回** | 日志、长文本 | `[ERROR] Connection timeout after 10s...` |
| **代码/脚本** | 语法严格，不能修改 | `def clean_data(df): df.dropna(inplace=True)...` |
| **错误信息** | 短但关键 | `PermissionError: Access denied to table users` |
| **关键决策** | 一两句话 | "我决定先隔离异常数据再逐个修复，而不是批量删除" |
| **噪声** | 无信息量 | 重复的错误重试、空输出、工具返回的冗余字段 |

##### 各类型压缩策略

**用户指令 → 不压缩，原样保留**

```
原因: 指令中的细微措辞差异可能完全改变任务方向

原始: "帮我找出所有异常交易，标记为可疑，但先不要通知用户"
压缩: "任务: 找出异常交易并标记"  ← 丢了"先不要通知用户"，致命

策略: 用户消息永远原样保留，不经过压缩器
```

**LLM 推理 → 最大压缩比，只保留结论**

```
原始 (800 token):
  "让我仔细看看这个结果...首先，我注意到 id=3421 的记录...
   其次，我发现时间戳异常...第三，金额是负数...
   综合以上三点，我认为这条记录可能是..."

压缩后 (80 token):
  "判断: id=3421 的记录疑似异常（时间戳异常 + 负金额）"

策略: 丢弃推理路径，只保留结论和关键证据
```

**工具调用信息 → 保留工具名，压缩参数描述**

```
原始:
  ToolCall(
    name="database_query",
    params={"sql": "SELECT id, name, balance FROM users
                    WHERE created_at > '2026-01-01'
                    ORDER BY balance DESC LIMIT 100",
            "connection": "prod_readonly"}
  )

压缩后:
  database_query → 查询 users 表 2026 年后记录，按 balance 降序取前 100

策略:
  - 工具名原样保留（仅 5-15 token，信息密度极高，压缩无收益）
  - 参数压缩为意图描述（去掉 SQL 细节，保留"查了什么"）
  - 返回结果用统计摘要（见下方"结构化返回"策略）
```

**结构化工具返回 → 统计摘要**

```
原始 (5000 token JSON):
  {"results": [{"id": 1, "name": "张三", "balance": 100},
               {"id": 2, "name": "李四", "balance": -50},
               ... 998 条 ...]}

压缩后:
  "database_query 返回 1000 条用户记录，balance 范围 -500 ~ 10000，
  其中 23 条余额为负，15 条超过 5000。原文: snap_0042"

策略: 统计特征 + 异常标注 + 快照引用，不保留单条记录
```

**非结构化工具返回（日志/文本） → 关键事件链提取**

```
原始 (8000 token 日志):
  [INFO] 14:22:10 Starting process...
  [INFO] 14:22:11 Connecting to DB...
  [WARN] 14:22:15 Connection slow, retry 1/3
  [WARN] 14:22:18 Connection slow, retry 2/3
  [ERROR] 14:22:20 Timeout after 10s
  ... 200 行 ...

压缩后:
  "数据库连接超时: 10秒内重试3次后失败。
   时间范围 14:22:10-14:22:20。完整日志原文: snap_0043"

策略: 提取关键事件链 + 异常模式，丢弃重复的同类日志
```

**代码/脚本 → 不压缩，只标记引用**

```
原因: 代码的任何字符修改都可能引入 bug，LLM 不能"摘要"代码

策略:
  - 原文不进入压缩器，直接存快照
  - compress() 仅生成一句描述: "生成了数据清洗脚本 clean_data.py (86行) → snap_0044"
  - extract() 提取逻辑摘要到 PersistentNotes: "清洗脚本逻辑为删除空值 + 格式化日期"
```

**错误信息 → 完整保留**

```
原因: 错误信息通常很短（< 100 token），但每个字都关键

策略: 错误消息原样保留在 ActiveContext.facts 中，不压缩、不摘要、不改写

示例:
  facts: [查询成功, 发现 23 条异常,
         ❌ 数据库写入失败: "PermissionError: INSERT denied on users"]
```

**关键决策 → 双重提取**

```
MainAgent 说: "考虑到数据量较大和向后兼容要求，我决定采用分批迁移策略，
             每批 500 条，逐批验证，而不是一次性全量迁移。"

extract() → PersistentNotes:
  [Turn 5] 决策: 采用分批迁移（500条/批），原因：数据量大 + 向后兼容

compress() → ActiveContext.facts:
  已决定采用分批迁移策略，500条/批
```

**噪声 → 直接丢弃**

```
噪声类型:
  - 完全相同的工具调用重试第 3/4/5 次
  - LLM 输出 "让我再试一次..." 然后重复上一步的操作
  - 工具返回了大量但完全无关的字段

策略: MetaSupervisor 硬规则层识别 → 在 raw_trace 中直接移除 →
      不送入压缩 LLM，不存档
```

##### 策略对照总表

| 内容类型 | 压缩策略 | 保留方式 | 是否进压缩 LLM |
|----------|----------|----------|:---:|
| 用户指令 | 原样保留 | ActiveContext.summary 引用 | 否 |
| LLM 推理 | 丢弃推理过程，只留结论 | ActiveContext.facts | 是（精简后） |
| 工具调用 | 保留工具名，参数压缩为意图 | ActiveContext.summary | 是 |
| 结构化返回 | 统计摘要 + 异常标注 | 快照 + ActiveContext.facts | 是（预处理后） |
| 非结构化返回 | 关键事件链提取 | 快照 + ActiveContext.summary | 是（预处理后） |
| 代码/脚本 | 不压缩，只标记引用 | 快照 + ActiveContext.facts | 否 |
| 错误信息 | 完整原样保留 | ActiveContext.facts | 否 |
| 关键决策 | extract() 双重提取 | PersistentNotes + ActiveContext.facts | 是（摘录） |
| 噪声 | 直接丢弃 | 不存档 | 否 |

---

#### 快照检索机制

MainAgent 看到的 ActiveContext 是摘要。当它需要原文细节时，通过内置工具按引用检索。

##### 检索工具

```
retrieve_snapshot(ref: str, query: str = None) -> SnapshotData

参数:
  ref:   快照 ID（来自 ActiveContext.snapshot_ref）
  query: 可选的过滤条件，如 "所有余额为负的记录" 或 "时间戳异常的条目"

返回:
  {
    "ref": "snap_0042",
    "turn": 5,
    "type": "tool_output",
    "tool": "database_query",
    "data": { 原始数据 }
  }
```

##### 三种使用场景

```
场景一（最常见，约 80%）:
  摘要信息足够 → MainAgent 直接决策 → 不调 retrieve_snapshot
  快照引用未被使用，零额外开销

场景二（约 15%）:
  摘要触发了进一步分析需求
  例: "23 条异常记录，原文 snap_0042"
      → MainAgent 判断需要看完整字段
      → 调 retrieve_snapshot("snap_0042")
      → 拿到 23 条完整记录 → 发现 created_at 集中在某时间段
      → 推断是批量导入错误 → 制定针对性修复方案

场景三（约 5%）:
  跨快照对比
  例: 需要对比 Turn 3 和 Turn 7 的查询结果差异
      → 调 retrieve_snapshot("snap_0015") 和 retrieve_snapshot("snap_0042")
      → 对比分析
```

##### 与普通 Agent 的对比

```
普通 Agent:
  原文一直在上下文里 → 不需要检索 → 但上下文已膨胀，长尾注意力衰减
  第 50 轮时，第 3 轮的信息几乎被模型"遗忘"

融合架构:
  原文在外部 → 需要时多一次工具调用 → 当前上下文仅 500 token，注意力集中
  检索回来的原文是"新鲜注入"的，LLM 对它的注意力是满的

  一次 retrieve_snapshot 的延迟远小于模型在膨胀上下文中推理的延迟
```

##### 快照生命周期

```
创建: compress() 每次执行时，同步将 raw_trace 写入快照文件
命名: snap_{turn_number}_{timestamp}，如 snap_0005_20260703T142215
存储: 本地文件系统，JSON 格式
索引: Orchestrator 维护 ref → 文件路径的映射表
过期: 任务完成后，快照可在用户确认后清理；PersistentNotes 保留
```

---

### 2. MainAgent（每轮必执行）

#### 接口定义

```
execute(active_context: ActiveContext) -> StepOutput
```

#### 核心限制

- 只接收 `ActiveContext`，不直接读取原始消息历史
- 遵循 `ActiveContext` 中的 `constraints` 和 `strategy`

#### 内置工具

除业务工具外，MainAgent 额外拥有一个上下文检索工具：

```
retrieve_snapshot(ref: str, query: str = None) -> SnapshotData

  按快照引用检索历史原文。当 ActiveContext 中的摘要信息不足以做出决策时使用。

  参数:
    ref:   快照 ID（来自 ActiveContext.snapshot_ref 或 PersistentNotes）
    query: 可选过滤条件，缩小返回范围

  典型用法:
    - 需要查看某轮工具返回的完整数据
    - 需要对比不同轮次的查询结果
    - 摘要中标注了"23条异常"但需要看具体字段值
```

#### 与现有 Agent 的关系

```
现有 Agent → 封装为 MainAgent
差异: 原本传入 messages 数组 → 改为传入 ActiveContext
```

#### StepOutput 结构

```
{
  response: str,             # LLM 响应文本
  tool_calls: List[ToolCall], # 工具调用记录
  tool_results: List[ToolResult], # 工具返回结果
  raw_messages: List[Message], # 完整原始消息（用于快照保存）
  metadata: {
    token_usage: int,
    is_empty: bool,
    error_count: int,
    repeated_calls: Dict[str, int]  # 工具名 → 重复次数
  }
}
```

---

### 3. MetaSupervisor（条件执行）

#### 接口定义

```
evaluate(step_output: StepOutput) -> MetaSignal | None
```

#### MetaSignal 枚举

| 信号 | 含义 | 触发后动作 |
|------|------|-----------|
| `null` | 一切正常，静默 | 无 |
| `CONTINUE` | 有小问题但可继续 | 注入纠正提示到下一轮上下文 |
| `PIVOT` | 方向偏差，需要转向 | 重写 strategy，下轮重新规划 |
| `ROLLBACK` | 严重错误，需要回退 | 恢复到上一个快照，重新执行 |
| `STOP` | 不可恢复 | 终止循环，展示完整上下文给用户 |

#### 两层检测架构

**硬规则层（规则引擎，零 token 消耗）**：

| 检测条件 | 触发信号 |
|----------|----------|
| `tool_call_failed > retry_limit` | `ROLLBACK` |
| `is_empty_response == true` | `CONTINUE`（提示"请给出有效输出"） |
| `loop_detected(same_call, repeat_n)` | `PIVOT` |
| `output_too_short or truncated` | `CONTINUE`（提示"请详细展开"） |
| `token_usage > threshold` | `CONTINUE`（提示"请精简输出"） |

**软判断层（轻量 LLM，仅在规则无法判断时调用）**：

```
触发条件: 硬规则层全通过，但存在"不明确"的信号
          （如输出方向性模糊、关键约束可能被忽视）

Prompt:   "仅评估当前轮的输出是否偏离任务目标或忽略关键约束。
          返回: NORMAL（正常）, DRIFT（偏离）, CONSTRAINT_VIOLATION（违反约束）"

输出映射:
  NORMAL              → null (静默)
  DRIFT               → PIVOT
  CONSTRAINT_VIOLATION → ROLLBACK

Token 消耗: ≤ 200 token（单轮输出 + 约束列表 + 简短问句）
```

#### 设计要点

- **80%+ 的轮次在硬规则层就返回**，不触发任何 LLM 调用
- 监督器每次调用是**纯函数**，无状态，本轮结束即销毁
- 不跟踪跨轮趋势（如"这个错误在缓慢恶化"）——这些由 `PersistentNotes` 间接提供
- 连续 N 次介入后自动触发熔断，不会循环注入

#### 监督器的三项风险规避

| 风险 | 规避方式 |
|------|----------|
| 压缩丢失关键信息 | 原文永存于外部快照，可通过 `snapshot_ref` 检索；关键约束每轮重置注入 |
| 监督器误判 | 建议而非指令："前一步输出异常，建议复查"；主 LLM 有权忽略假阳性 |
| 循环注入 | 熔断检查：介入次数 ≥ 阈值 → 自动升级为人工决策 |

---

### 4. Orchestrator（纯代码，非 LLM）

#### 职责

1. 持有三个组件的实例引用
2. 持有 `PersistentNotes` 引用
3. 持有关键约束列表（从初始 System Prompt 提取）
4. 执行主循环的数据流编排
5. 调用 MainAgent 前做 token 预检查（纯计算，非 LLM）
6. 处理 `MetaSignal` 的路由
7. 管理外部快照存储

#### precheck_context 预检查逻辑

```
precheck_context(system_prompt, skill_content, user_message, window_limit) -> bool:

  estimated = len(system_prompt)
            + len(skill_content or "")
            + len(user_message)
            + 500       # ActiveContext 上限
            + 200       # 安全余量

  if estimated > window_limit * 0.8:
    # 返回详细诊断信息给用户
    return False, {
      "system_prompt_tokens": len(system_prompt),
      "skill_tokens":          len(skill_content or ""),
      "user_msg_tokens":       len(user_message),
      "active_context_max":    500,
      "estimated_total":       estimated,
      "window_limit":          window_limit,
      "suggestions": [
        "精简 skill 定义",
        "将大文档保存为文件，通过工具引用而非粘贴全文",
        "拆分任务为多个子任务分批执行",
        "使用更大窗口的模型"
      ]
    }

  return True, None
```

#### handle_signal 路由逻辑

```
handle_signal(meta_signal):
  switch meta_signal.type:

    case CONTINUE:
      # 将纠正提示注入下一轮的 raw_trace
      context_manager.inject(meta_signal.correction_hint, raw_trace)
      intervention_counter += 1

    case PIVOT:
      # 用信号中的新策略替换 active_context.strategy
      update_strategy(meta_signal.new_strategy)
      intervention_counter += 1

    case ROLLBACK:
      # 从 snapshot_ref 恢复完整上下文
      restored_context = load_snapshot(meta_signal.rollback_to_ref)
      inject_into_next_turn("上次尝试失败，原因: " + meta_signal.failure_reason)
      intervention_counter += 2  # rollback 更严重，计数器加更多

    case STOP:
      terminated = true
      present_to_human(
        last_snapshot_ref=current_snapshot_ref,
        persistent_notes=persistent_notes,
        failure_context=meta_signal.detail
      )

  # 熔断检查
  if intervention_counter >= 3:
    terminated = true
    escalate_to_human(
      "连续介入已达 {n} 次上限，需要人工决策。\n"
      "最近介入历史: {intervention_history}\n"
      "完整上下文快照: {snapshot_refs}"
    )
```

---

## 双层记忆模型

```
┌─────────────────────────────────────────────┐
│              PersistentNotes                 │
│            (跨轮累积，只增不删)                │
│                                             │
│  [Turn 1] 决策: 选择用 Tool A 查询数据       │
│  [Turn 2] 发现: Tool A 返回格式需要预处理     │
│  [Turn 3] 决策: 采用方案 X 处理异常情况       │
│  [Turn 5] 发现: 方案 X 有兼容性问题           │
│  ...                                        │
│                                             │
│  特点: 只存关键决策和发现，不存原始输出        │
│        append 机制，已有条目不可修改           │
└──────────────┬──────────────────────────────┘
               │
               │  参与压缩
               ▼
┌─────────────────────────────────────────────┐
│              ActiveContext                   │
│           (每轮重新生成，用完即弃)              │
│                                             │
│  任务状态: 处理异常情况                       │
│  事实: [A 需要预处理, X 有兼容性问题]          │
│  约束: [不修改数据库, 保持向后兼容]            │
│  战略: 寻找方案 X 的替代方案                  │
│  下步: [列出可能的替代方案]                    │
│  原文引用: snap_0042                         │
│                                             │
│  大小: ≤ 500 token                          │
└─────────────────────────────────────────────┘
```

### 三层信息生命周期

| 层 | 存储位置 | 内容 | 生命周期 | 检索方式 |
|----|---------|------|---------|---------|
| **PersistentNotes** | 文件/数据库 | 关键决策、发现、里程碑 | 跨轮累积 | compress() 时自动合并 |
| **ActiveContext** | 内存（每轮重建） | 当前状态、约束、下步计划 | 单轮 | MainAgent 直接读取 |
| **外部快照** | 文件存储 | 完整原始上下文 | 永久 | 按 `snapshot_ref` 工具检索 |

---

## 上下文窗口超限分析

### 跨轮累积 vs 单轮爆炸

融合架构解决了"跨轮累积增长"导致超限的问题，但"单轮输入过大"仍然可能超限：

```
                    ┌────────────────────────────┐
                    │  Token 超出窗口的两种方式    │
                    └────────────────────────────┘
                                    │
            ┌───────────────────────┴───────────────────────┐
            ▼                                               ▼
    ┌───────────────┐                               ┌───────────────┐
    │  跨轮累积增长  │                               │  单轮输入过大  │
    │               │                               │               │
    │  ✅ 已解决     │                               │  ⚠️ 需额外保险  │
    │  每轮只看摘要  │                               │               │
    └───────────────┘                               └───────┬───────┘
                                                    ┌───────┴───────┐
                                                    ▼               ▼
                                            ┌───────────┐   ┌───────────┐
                                            │ 路径一     │   │ 路径二     │
                                            │ 当前指令   │   │ 压缩器输入 │
                                            │ 过大       │   │ 过大       │
                                            └───────────┘   └───────────┘
```

### 路径一：当前轮指令超过窗口

MainAgent 接收的不只是 ActiveContext：

```
发送给 MainAgent 的 messages:

  [system_prompt]          ← 可能有几千 token
  [skill 全文]              ← 可能有 3000 token
  [用户刚发的消息]           ← 可能包含粘贴的大段文本
  [ActiveContext]           ← ≤ 500 token
  ─────────────────────
  合计完全可能超过窗口
```

这些内容全属于"当前轮指令"，不会被压缩。如果用户粘贴了一份 10 万字的文档要求分析，配上一个 5000 token 的 skill，加上 3000 token 的系统提示词——这一轮就可能超出窗口。

**这不是压缩器的问题，而是当前任务本身所需的输入塞不下。**

### 路径二：压缩器自身输入超过窗口

压缩器本身也是一次 LLM 调用，它接收的输入包含上一轮 MainAgent 的完整输出和工具返回结果。如果上一轮的工具返回了 20 万行日志，`raw_trace` 本身就超过了窗口，压缩器还没开始工作就已经炸了。

### 两种超限的保险总览

| 路径 | 场景 | 保险 |
|------|------|------|
| 跨轮累积 | 历史膨胀 | ✅ 每轮压缩为摘要（ActiveContext ≤ 500 token） |
| 路径一：当前指令过大 | 用户粘贴大文档 + 大 skill + 长 system prompt | ⚠️ MainAgent 调用前预检查 |
| 路径二：压缩器输入过大 | 单轮工具返回巨量数据 | ⚠️ 规则预处理器（非 LLM）截断 |

---

## 单轮超限保险机制

### 保险一：MainAgent 调用前预检查（针对路径一）

Orchestrator 在调用 MainAgent **之前**做一次纯计算校验（非 LLM 调用）：

```
Orchestrator 调用 MainAgent 前：

  estimated_tokens = len(system_prompt)
                   + len(skill_content)        # 若有
                   + len(user_message)         # 用户刚发的消息
                   + 500                       # ActiveContext 上限
                   + 200                       # 安全余量

  if estimated_tokens > 模型窗口上限 × 0.8:
    → 不调用 MainAgent
    → 直接返回给用户：

      "当前任务的指令本身超过了上下文窗口限制:
        - System Prompt:       {估算 token 数}
        - Skill 内容:          {估算 token 数}
        - 用户消息:            {估算 token 数}
        - ActiveContext:       ≤ 500
        ─────────────────────────────
        合计:                  {估算 token 数}
       模型窗口上限:           {模型窗口 token 数}

       建议操作:
        1. 精简 skill 定义
        2. 将大文档保存为文件，通过工具引用而非粘贴全文
        3. 拆分任务为多个子任务分批执行
        4. 使用更大窗口的模型"
```

这不是架构缺陷，是**输入校验**——就像不能把 10GB 文件塞进 4GB 内存。校验本身零 token 消耗。

### 保险二：规则预处理器（针对路径二）

ContextManager 内部，在调用压缩 LLM **之前**，先过一层规则预处理器（纯规则，非 LLM）：

```
ContextManager 接收上一轮的工具输出:

  原始工具输出: 20 万行日志 (~50000 token)
      │
      ▼
  ┌─────────────────────────────────────────────┐
  │  规则预处理器（非 LLM，零 token 消耗）        │
  │                                             │
  │  if len(tool_output) > 阈值 (如 4000 token): │
  │    → 不把原文送进压缩 LLM                     │
  │    → 根据数据类型选择截断策略：               │
  └─────────────────────────────────────────────┘
      │
      ├── 策略 A: 头尾保留（适用于日志/列表）
      │    保留前 100 行 + 后 100 行
      │    中间替换为 "[中间省略 {N} 行]"
      │    原文完整存入快照
      │
      ├── 策略 B: 统计摘要（适用于结构化数据）
      │    统计行数、字段分布、异常数量
      │    替换为: "返回 {总行数} 条记录，
      │             其中 ERROR {n} 条，WARN {m} 条"
      │    原文完整存入快照
      │
      └── 策略 C: 关键词提取（适用于非结构化文本）
           提取前 N 个关键段落
           替换为: "[原文 {N} 字已存档，关键段落: ...]"
           原文完整存入快照
      │
      ▼
  预处理后的工具输出: 统计摘要 (~200 token)
      │
      ▼
  送入压缩 LLM → 正常工作，安全
```

**两层压缩结构**：

```
   原始大输出
       │
       ▼
   规则预处理器（非 LLM）     ← 保险：纯规则截断/统计
       │                       保证不把超过 LLM 窗口的数据送入 LLM
       ▼
   压缩 LLM                  ← 正常工作：语义摘要提炼
       │
       ▼
   ActiveContext (≤ 500 token)
```

**关键原则**：规则预处理器不做语义理解，只做数据量控制。真正的语义压缩留给 LLM。两者分工明确——预处理器保证"输入端不炸"，LLM 保证"输出端有质量"。

---

## 端到端数据流示意

```
Turn N 开始:

Step 1 (压缩):
  输入: raw_trace(上次压缩后 + 新消息), persistent_notes, constraints
  动作: 压缩为 ActiveContext + 保存快照到外部存储
  输出: ActiveContext(snapshot_ref="snap_0042")

Step 2 (执行):
  输入: ActiveContext
  动作: LLM 推理 + 工具调用
  输出: StepOutput(response="方案Y可行，需要验证...", tool_calls=[...])

Step 3 (记忆):
  输入: StepOutput
  动作: 提取关键决策 → "发现方案Y可能替代X"
  输出: persistent_notes (新增一条)

Step 4 (监督):
  输入: StepOutput (仅当前轮)
  硬规则层: tool_call_failed=0 ✓, is_empty=false ✓, loop_detected=false ✓
            → 全通过，跳过 LLM 层
  输出: null (静默)

Step 5 (循环控制):
  meta_signal=null → 无介入
  intervention_counter 保持为 0
  → 进入 Turn N+1

---

Turn N+1 开始:

  raw_trace = raw_trace + [Turn N 的消息]
  → 继续执行 Step 1...

---

假设 Turn N+5 出现问题:

Step 4 (监督):
  硬规则层: same_tool_call_repeated(3) → true
  输出: MetaSignal(type=PIVOT, new_strategy="当前路径重复失败，尝试其他方案")

Step 4a (介入):
  orchestrator.handle_signal(PIVOT)
  → update_strategy("尝试其他方案")
  → intervention_counter = 1

Step 1 (Turn N+6):
  上一轮信号 = PIVOT, "尝试其他方案"
  → ActiveContext.strategy = "尝试其他方案"
  → MainAgent 收到新方向

---

如果 Turn N+7 ~ N+9 仍然有问题:

  intervention_counter: 1 → 2 → 3

Step 5 (熔断):
  intervention_counter >= 3
  → escalate_to_human()
  → 展示 PersistentNotes + 所有快照引用
  → 终止循环
```

---

## Token 消耗估算

以一次 20 轮的典型任务为例（15 轮正常，3 轮有小异常，2 轮需要转向）：

| | 原始单 Agent | COMPASS 原版 | 融合架构 |
|---|---|---|---|
| 主 LLM 上下文 | 持续膨胀 | 每轮 300 token | 每轮 500 token |
| 压缩 LLM 调用 | 无 | 每轮 1 次 | 每轮 1 次 |
| 监督 LLM 调用 | 无 | 每轮 1 次 | 仅在异常轮次 |
| 监督总调用次数 | N/A | 20 次 | ≈ 5 次（规则层拦截 15 次） |
| 异常响应方式 | LLM 自行发现 | MetaThinker 每轮评估 | 规则层先行，LLM 层兜底 |
| 监督层节省 | N/A | 0% | ≈ 75% |

---

## 对比总结

| 维度 | 原始方案（三支架构） | COMPASS 指令 | 本融合方案 |
|------|:---:|:---:|:---:|
| **监督频率** | 例外驱动 | 每轮必执 | 例外驱动（规则层先行） |
| **压缩策略** | 按需触发 | 每轮必执 | 每轮必执 |
| **记忆模型** | 单层 | 双层 | 三层（含原文快照） |
| **控制信号** | 自然语言注入 | 枚举值路由 | 枚举值路由 |
| **关键约束保持** | 未显式设计 | 每轮重置注入 | 每轮重置注入 |
| **监督器状态** | 未限定 | 未限定 | 纯函数，无状态 |
| **Token 开销** | 低 | 高（双 LLM 每轮调用） | 中（压缩每轮调用，监督例外） |
| **关键约束保持** | 无 | 每轮注入 | 每轮注入 |
| **故障恢复** | 注入消息 | 未详细定义 | 快照回退 + 熔断升级 |

---

## 实施路径（参考）

### 阶段 1：压缩 + 双层记忆（收益最大，风险最低）

- 实现 ContextManager，含 compress() / extract()
- 实现 PersistentNotes 存储
- 实现外部快照保存与检索
- MainAgent 暂时不变，先验证压缩质量

### 阶段 2：接入监督（渐进式加入）

- 实现 MetaSupervisor 的硬规则层
- 接入枚举信号路由至 Orchestrator
- 人工验证规则命中率和误报率

### 阶段 3：轻量 LLM 监督 + 熔断

- 加入软判断层（轻量 LLM 调用）
- 实现 intervention_counter + 熔断逻辑
- 实现 ROLLBACK 快照恢复

### 阶段 4：全面测试与调参

- 用真实任务验证压缩质量
- 调整硬规则阈值
- 验证 token 节省效果
