# CAT：Context as a Tool 上下文压缩方案

## 1. 核心思想

### 1.1 问题

LLM Agent 在执行长程任务时面临上下文窗口困境：

- 随着交互步数增加，历史消息持续膨胀
- 盲目追加历史记录会导致模型**遗忘核心目标**（注意力衰减）
- 旧的错误尝试、调试日志、冗余推理过程持续占据 token，干扰当前判断
- 传统"每隔 N 轮做一次自动摘要"的方式，摘要生成者**缺乏全局认知**，可能丢弃关键信息、保留废话

### 1.2 创新

CAT 的核心创新：**将上下文压缩注册为 Agent 的一等公民工具（First-Class Tool），让模型自主决策何时压缩、压缩什么**。

```
传统方案:  代码每 N 轮自动压缩  → 模型被动接收摘要
CAT 方案:  模型主动调用压缩工具  → 模型在具有全局认知的前提下自主归档
```

模型自己知道：
- 哪些尝试是没用的废话，可以丢弃
- 哪些修改是至关重要的，必须保留
- 什么时候完成了一个阶段性里程碑，值得归档
- 什么时候方向错了需要清理思路，重新聚焦

### 1.3 与"被动摘要"的本质区别

| 维度 | 被动摘要（每 N 轮自动） | CAT（模型自主调用） |
|------|:---:|:---:|
| 触发者 | 代码定时器 | 模型自身判断 |
| 压缩时认知状态 | 外部摘要模型，缺乏上下文 | 主模型有完整全局认知 |
| 摘要质量 | 可能丢失关键细节 | 知道什么关键、什么是噪声 |
| 时机选择 | 固定间隔，无视任务节奏 | 在里程碑/转向点归档 |
| Token 效率 | 低（可能压缩了不需要压缩的） | 高（只在有价值时压缩） |

---

## 2. 上下文三段式划分

每次发送给大模型的 Prompt 严格维护成**三个功能区块**：

```
┌─────────────────────────────────────────────────────┐
│  Q - 固定片段                                        │
│  永远不动的内容：系统提示词 + 用户最初的任务终极目标      │
│  大小：固定，约 1000~5000 token                        │
├─────────────────────────────────────────────────────┤
│  M - 长期记忆片段                                    │
│  由历史轨迹压缩演进而来的高保真、可操作的紧凑摘要        │
│  大小：随任务演进而增长，但远小于原始历史                 │
│  特性：只增不删，每次 condense_context 调用追加新条目    │
├─────────────────────────────────────────────────────┤
│  I - 工作记忆片段                                    │
│  只保留最近 k 步（5~10 轮）的高保真原始聊天与工具交互记录 │
│  大小：可控，有上限                                    │
│  特性：每次 condense_context 调用后裁剪到最近 1~2 轮     │
└─────────────────────────────────────────────────────┘
```

实际发送给 LLM 的消息结构：

```python
messages = [
    {"role": "system", "content": Q},          # 固定片段
    {"role": "system", "content": M},          # 长期记忆（动态增长）
    *I,                                         # 工作记忆（最近 k 轮原始记录）
]
```

---

## 3. 工具定义：condense_context

### 3.1 JSON Schema

```json
{
  "name": "condense_context",
  "description": "当历史交互轨迹过长、或者你刚刚完成了一个阶段性的重要子任务时调用此工具。它会把过去复杂的调试、报错和尝试过程压缩为精简的长期记忆，以释放上下文窗口并防止逻辑混乱。",
  "parameters": {
    "type": "object",
    "properties": {
      "summary_of_completed_subtask": {
        "type": "string",
        "description": "简要总结从上一次压缩到现在，你刚刚完成了哪部分工作（例如：成功修复了xx模块的Bug）。"
      },
      "current_system_status": {
        "type": "string",
        "description": "当前系统的最新核心状态、关键变量或修改后的文件列表。"
      },
      "failed_attempts_and_lessons": {
        "type": "string",
        "description": "在这期间你踩了哪些坑，哪些方法尝试后失败了，避免后续重复犯错。"
      }
    },
    "required": [
      "summary_of_completed_subtask",
      "current_system_status",
      "failed_attempts_and_lessons"
    ]
  }
}
```

### 3.2 三个参数的设计意图

| 参数 | 设计意图 | 为什么不能自动生成 |
|------|---------|-------------------|
| `summary_of_completed_subtask` | 建立阶段性的"任务账本"，让模型知道已经做了什么 | 代码无法判断什么算"一个子任务完成" |
| `current_system_status` | 提供当前状态的基线快照，下次从这个基线继续 | 哪些状态变量是关键的，只有模型知道 |
| `failed_attempts_and_lessons` | 避免重复犯错——同样的错误不会犯两次 | 哪些失败值得记住、原因是什么，需要语义判断 |

### 3.3 触发时机指南

模型应在以下情况**优先**调用 `condense_context`：

1. **子任务完成**：成功解决了一个棘手的报错或完成了某一个子步骤（如配置好了环境、写完了一个核心函数）
2. **策略转向**：发现之前的尝试失败了，准备调转方向尝试新策略
3. **上下文过长**：感觉对话内容变得冗长（例如超过 15 轮交互）
4. **关键发现**：中间发现了一个重要的约束条件或认识，需要永久记录

---

## 4. 系统提示词改造

在系统提示词中加入以下记忆管理守则：

```markdown
## 记忆与上下文管理守则

### 长程任务的挑战
你正在处理一个复杂的长程任务。随着交互步数增加，盲目追加历史记录会导致你遗忘核心目标、产生语义漂移。

### 主动管理记忆
你拥有管理自身记忆的最高权限。请随时监控你的上下文长度。

### 触发规则
当你遇到以下情况时，必须优先调用 `condense_context` 工具：
- 成功解决了一个棘手的报错或完成了某一个子步骤（如配置好了环境、写完了一个核心函数）
- 发现之前的尝试失败了，准备调转方向尝试新策略
- 感觉对话内容变得冗长（例如超过 15 轮交互）

### 压缩后的变化
调用该工具后，后台系统会：
1. 把你提交的结构化摘要永久放入"长期记忆片段"（M）中
2. 清空最近的详细交互日志
3. 你接下来看到的是：[系统提示] + [洗练后的长期记忆] + [最新的环境反馈]

### 填写原则
- summary_of_completed_subtask：聚焦于"做完了什么"，不是"做了什么"
- current_system_status：写出让未来的你能快速恢复上下文的关键状态
- failed_attempts_and_lessons：写出"如果再来一次，什么是可以跳过的坑"
```

---

## 5. 后端代码逻辑

### 5.1 核心流程

当模型在流式输出中决定调用 `condense_context` 时，后端执行以下操作：

```python
# messages 结构: [System(Q), LongTermMemory(M), ...WorkingMemory(I)...]

async def handle_context_tool(tool_args, messages):
    # ═══ 第 1 步：提取模型自己生成的结构化摘要 ═══
    completed = tool_args.get("summary_of_completed_subtask")
    status = tool_args.get("current_system_status")
    lessons = tool_args.get("failed_attempts_and_lessons")

    # ═══ 第 2 步：组装长期记忆增量 ═══
    new_memory_increment = f"""
### 阶段性进展总结:
- **已完成任务**: {completed}
- **当前系统状态**: {status}
- **失败教训与避坑指南**: {lessons}
"""

    # ═══ 第 3 步：更新长期记忆片段 M ═══
    # 在 messages 中找到存放长期记忆的那个特定消息，将新内容追加进去
    # 如果是第一次调用，则新建一条 role: system 的记忆消息
    update_long_term_memory_in_history(messages, new_memory_increment)

    # ═══ 第 4 步：裁剪工作记忆 I —— 关键瘦身动作 ═══
    # 清空除了最后 1~2 轮验证结果之外的所有中间 ReAct 交互日志
    # （Bash 输出、代码报错等全部移除）
    # 这样下一次迭代时，模型看到的是：
    # [系统提示] + [洗练后的长期记忆] + [最新的环境反馈]
    crop_working_memory(messages, retain_last_n_turns=2)

    # ═══ 第 5 步：反馈 Tool Response ═══
    messages.append({
        "role": "tool",
        "tool_call_id": current_call_id,
        "name": "condense_context",
        "content": "上下文压缩成功。冗余历史已清除，最新的长期记忆已归档。请继续你的下一步任务。"
    })
```

### 5.2 Memory Update 详细逻辑

```python
def update_long_term_memory_in_history(messages, increment):
    """
    在 messages 中定位或创建长期记忆消息，追加新内容。
    M 消息的特征：role = "system"，content 以特定标记开头。
    """
    memory_marker = "[LONG_TERM_MEMORY]"

    # 查找已有的长期记忆消息
    for msg in messages:
        if msg["role"] == "system" and msg["content"].startswith(memory_marker):
            # 追加到现有记忆
            msg["content"] += "\n\n" + increment
            return

    # 首次调用：创建新的长期记忆消息
    # 插入位置：在 Q（系统提示）之后，I（工作记忆）之前
    memory_msg = {
        "role": "system",
        "content": memory_marker + "\n\n" + increment
    }
    # 插入到固定片段之后
    insert_after_fixed_segment(messages, memory_msg)
```

### 5.3 裁剪策略

```python
def crop_working_memory(messages, retain_last_n_turns=2):
    """
    裁剪工作记忆，只保留最近 N 轮对话。
    一轮 = 用户消息 + 模型响应 + 工具调用 + 工具结果。
    """
    # 找到固定片段和长期记忆的边界
    boundary_idx = find_working_memory_start(messages)

    # 从后往前数 N 轮，保留
    working_memory = messages[boundary_idx:]
    turns = group_into_turns(working_memory)

    if len(turns) <= retain_last_n_turns:
        return  # 不用裁剪

    # 只保留最后 N 轮
    retained = turns[-retain_last_n_turns:]
    messages[boundary_idx:] = flatten_turns(retained)
```

---

## 6. 被动兜底机制

### 6.1 问题

如果直接使用未经过压缩微调的模型（如 GPT-4o），它们可能比较"懒"，不愿意主动调用 `condense_context`。

### 6.2 兜底策略

当代码检测到 `messages` 的总 Token 数超过当前模型上下文窗口的 **50%** 且模型这一步没有调用 `condense_context` 时，在用户消息前强制注入一条轻量提示：

```python
async def check_context_pressure(messages, model_window_limit):
    current_tokens = estimate_token_count(messages)
    threshold = model_window_limit * 0.5  # 模型窗口的 50%

    if current_tokens > threshold:
        # 检查上一步模型是否已经调用了 condense_context
        last_assistant_msg = get_last_assistant_message(messages)
        if not has_tool_call(last_assistant_msg, "condense_context"):
            # 注入提示
            hint = (
                "[系统提示] 你的工作记忆已接近上限 "
                f"（当前约 {current_tokens} token），"
                "建议优先调用 condense_context 工具整理记忆后再回答。"
            )
            messages.append({"role": "user", "content": hint})
            return True  # 已注入提示

    return False  # 无需干预
```

### 6.3 兜底 vs 自动压缩

> 这种兜底方案比"每隔 10 轮就自动做一次 Summary"的高明之处在于：摘要的生成是由大模型在具有全局认知的前提下写出的。它自己知道哪些尝试是没用的废话可以丢弃，哪些修改是至关重要的必须保留。

---

## 7. 优势与局限

### 7.1 优势

| 优势 | 说明 |
|------|------|
| **模型有全局认知** | 模型自己判断什么关键、什么是噪声，不依赖外部启发式规则 |
| **时机精准** | 在里程碑节点归档，而非固定间隔打断模型思考 |
| **高 Token 效率** | 只在有价值时压缩，不浪费 token 压缩无意义内容 |
| **语义保真** | 模型自己写摘要，"翻译"过程不丢语义 |
| **实现简单** | 只需注册一个工具 + 拦截响应 + 裁剪消息数组 |

### 7.2 局限

| 局限 | 说明 | 可能的改进方向 |
|------|------|--------------|
| **依赖模型主动性** | 未微调的模型可能不调用 | 兜底提示注入（见第 6 节） |
| **无内容分类** | 所有内容统一压缩，不区分类型 | 可结合内容分类体系做差异化处理 |
| **原文不可恢复** | 压缩后原始交互记录被丢弃 | 需要外部快照存储 + 检索机制 |
| **缺少质量监督** | 压缩质量完全依赖模型自身判断 | 可引入独立的压缩质量评估 |
| **长期记忆只能追加** | 错误归档后无法修正 | 需要逻辑标记或版本化机制 |
| **无回退能力** | 压缩操作不可逆 | 需要检查点（Checkpoint）机制 |

---

## 8. 本项目实施计划

### 8.1 CAT 模式在策略体系中的定位

在整个可扩展策略体系中，CAT 模式的开关组合：

```
compress_every_round   = False   # 不每轮自动压缩
register_condense_tool = True    # 注册 condense_context 工具给模型
enable_supervisor      = False   # 不启用 MetaSupervisor
fallback_mode          = "hint"  # 超阈值时注入提示，不硬拦截
```

### 8.2 需要新建的文件

#### `src/context/__init__.py` —— 包初始化

空文件，标记 `context` 为 Python 包。

#### `src/context/memory.py` —— CatMemory 核心类

管理 Q/M/I 三段式上下文，持久化到 JSON 文件。

```
CatMemory
├── 属性
│   ├── q_system_prompt: str       # 系统提示词（固定不动）
│   ├── q_task_goal: str           # 用户任务终极目标（固定不动）
│   ├── m_entries: list[dict]      # 长期记忆条目列表
│   │   └── 每条: {turn, timestamp, summary, status, lessons}
│   ├── last_condense_turn: int    # 上次调用 condense_context 的轮次
│   ├── _storage_dir: Path         # 持久化目录
│   └── _session_id: str          # 会话 ID
│
├── 方法
│   ├── set_q(system_prompt, task_goal)
│   ├── check_pressure(estimated_tokens, model_window_limit)
│   │   └── 超过窗口 50% 返回 "should_compress"，否则 "normal"
│   ├── condense(summary, status, lessons)
│   │   └── 效果: M 追加1条 + I 裁剪到最近2轮 + 保存
│   ├── save() / load()
│   └── get_m_summary_text() → 拼接 M 层文本，供注入 session.events
```

持久化文件：`conversations/sessions/<session_id>/cat_memory.json`

```json
{
  "q_system_prompt": "...",
  "q_task_goal": "...",
  "m_entries": [
    {
      "turn": 5,
      "timestamp": "2026-07-03T14:22:15",
      "summary": "修复了数据库连接超时问题",
      "status": "prod_readonly 连接正常，3306 端口已放开",
      "lessons": "防火墙规则未包含开发机器 IP → 已添加白名单"
    }
  ],
  "last_condense_turn": 5
}
```

#### `src/context/cat_tool.py` —— condense_context 工具

注册为 ADK FunctionTool，模型调用时触发记忆压缩。

```python
# 核心设计：模块级单例桥接
# ADK 工具是普通函数，需要能访问到 CatMemory 实例

_current_memory: CatMemory | None = None

def set_memory(memory: CatMemory):
    global _current_memory
    _current_memory = memory

def condense_context(
    summary_of_completed_subtask: str,
    current_system_status: str,
    failed_attempts_and_lessons: str,
) -> str:
    """CAT 上下文压缩工具"""
    if _current_memory:
        _current_memory.condense(
            summary_of_completed_subtask,
            current_system_status,
            failed_attempts_and_lessons
        )
    return "上下文压缩成功。冗余历史已清除，长期记忆已归档。请继续下一步任务。"
```

#### `src/context/adk_inject.py` —— Session Events 注入

执行压缩时，**不新建 ADK session**，而是直接裁剪当前 session 的 events 列表。

```python
def inject_memory_to_session(
    session_service: InMemorySessionService,
    app_name: str,
    user_id: str,
    session_id: str,
    m_summary_text: str,
    recent_event_count: int,  # I 层保留最近多少个 Event（非轮次，按 Event 数计）
) -> list[Event]:
    """
    裁剪当前 session 的 events，将 M 层摘要作为 Event 插入。
    原有 events 备份到外部存储后再裁剪。

    session.events 变化:
      裁剪前: [e1, e2, e3, ... e50]
                           ↑ 保留最近 N 个
      裁剪后: [M摘要Event, e48, e49, e50]

    原始 events 备份在 CatMemory.save() 时一并写入 cat_memory.json。
    """
    # 1. 获取存储层 session 的 events 引用
    storage = session_service.sessions[app_name][user_id][session_id]

    # 2. 备份全部原始 events（由 CatMemory 管理）
    all_events = list(storage.events)

    # 3. 裁剪：保留最近 N 个 Event
    retained = all_events[-recent_event_count:]

    # 4. 构建 M 摘要 Event
    summary_event = Event(
        author="system",
        content=types.Content(
            role="model",
            parts=[types.Part(text=f"[长期记忆]\n{m_summary_text}")]
        ),
    )

    # 5. 替换存储中的 events
    storage.events = [summary_event] + retained

    # 6. 返回被裁剪掉的原始 events（用于外部备份）
    return all_events[:-recent_event_count]
```

**为什么用"保留最近 N 个 Event"而不是"保留最近 K 轮"**：ADK 的 events 是扁平列表，"轮次"的边界需要解析才能判断。CAT 模式追求简单，直接用 Event 数量控制 I 层大小，避免引入轮次解析的复杂度。

### 8.3 需要修改的文件

#### `src/config.py` —— 新增配置项

```python
# 新增:
COMPRESSION_MODE: str = "none"     # "none" | "cat" | "auto" | "fusion"
MODEL_WINDOW_LIMIT: int = 128_000  # 模型上下文窗口上限（估算用）
CAT_PRESSURE_RATIO: float = 0.5    # 压力提示阈值（窗口占比，默认 50%）
CAT_I_RETAIN_EVENTS: int = 20     # 压缩后 I 层保留的最近 Event 数
```

`check_pressure()` 的计算逻辑：

```python
def check_pressure(self, estimated_tokens: int, model_window: int) -> str:
    if estimated_tokens > model_window * settings.CAT_PRESSURE_RATIO:
        return "should_compress"
    return "normal"
```

不同模型的 50% 阈值示例：

| 模型 | 窗口大小 | 50% 阈值 |
|------|---------|---------|
| GPT-4o | 128k | 64k |
| Claude 3.5 Sonnet | 200k | 100k |
| DeepSeek-V3 | 128k | 64k |
| Gemini 2.0 Flash | 1M | 500k |

#### `src/agent.py` —— 条件注册工具 + 记忆守则

当 `COMPRESSION_MODE == "cat"` 时：

```python
from src.config import settings
from src.context.cat_tool import condense_context

tools = [skill_toolset]

if settings.COMPRESSION_MODE == "cat":
    from google.adk.tools import FunctionTool
    tools.append(FunctionTool(condense_context))
    instruction += CAT_MEMORY_GUIDELINES  # 追加记忆管理守则（见本文档第 4 节）

root_agent = Agent(
    ...,
    instruction=instruction,
    tools=tools,
)
```

`COMPRESSION_MODE == "none"` 时行为完全不变。

#### `run.py` —— 记忆生命周期管理

改动集中在 `COMPRESSION_MODE != "none"` 分支，`"none"` 时完全走原有逻辑：

```
启动时（while 循环前）:
  1. CatMemory.load() → 恢复上次会话的记忆状态
  2. CatMemory.set_q(agent.instruction, "")  → 把 System Prompt 作为 Q
  3. cat_tool.set_memory(memory)             → 工具函数能访问到实例

每轮开始前:
  4. memory.check_pressure() →
     如果 should_compress: 在 user_input 前追加压力提示文本
  5. 正常调用 runner.run_async()，不做额外处理

每轮执行中（ADK event 循环）:
  6. 正常收集 events，跟现在一样

每轮结束后:
  7. 检测本轮 events 中是否有 condense_context 的 function_call + function_response
     → 如果有: memory 已在工具内部完成 M 更新
     → 调用 inject_memory_to_session() 裁剪 session.events
     → 原始 events 存入 memory 的备份区，一并持久化
  8. memory.save()
```

**关键设计决策**：`run.py` 的 `runner.run_async()` 外层逻辑不变——不把所有上下文拼成一条消息发给 ADK，不走 `build_messages()` 这条路径。因为 CAT 模式下，历史本就在 ADK 的 session.events 中（全量累积），模型已经能看到。我们只需要在压缩时机**裁剪 session.events + 注入 M 摘要**，而不需要接管上下文组装。

### 8.4 文件清单

| 文件 | 类型 | 说明 |
|------|:---:|------|
| `src/context/__init__.py` | 新建 | 包初始化 |
| `src/context/memory.py` | 新建 | CatMemory 核心类（~120 行） |
| `src/context/cat_tool.py` | 新建 | condense_context 工具 + 单例桥接（~40 行） |
| `src/context/adk_inject.py` | 新建 | Session events 裁剪注入（~50 行） |
| `src/config.py` | 修改 | +4 个配置项（~10 行） |
| `src/agent.py` | 修改 | 条件注册工具 + 追加记忆守则（~25 行） |
| `run.py` | 修改 | 记忆生命周期管理（~50 行） |

**总新增：约 300 行，不动 ADK 框架代码。**

### 8.5 核心流程时序

```
Turn 1~12（正常运行，无压缩触发）:

  每轮:
    runner.run_async() → ADK 正常累积 events
    CatMemory 不做任何干预
    session.events 线性增长


Turn 13（压力触发）:

  每轮开始前:
    memory.check_pressure() → 超过窗口 50% → "should_compress"
    → user_input 前面追加压力提示

  模型收到: System Prompt + 全部历史 + "[系统提示]建议调用 condense_context"


Turn 14（模型决定压缩）:

  模型判断: "日志分析阶段已完，下面要导出CSV，该归档了"
  模型调用: condense_context(summary=..., status=..., lessons=...)
  CatMemory.condense() →
    M 追加 1 条
    标记 last_condense_turn = 14

  本轮结束后:
    检测到 condense_context 调用
    inject_memory_to_session():
      session.events 裁剪前: [e1, e2, ... e250]  ← 约 32k token
      保留最近 20 个 Event
      session.events 裁剪后: [M摘要Event, e231, ... e250]  ← 约 3k token
    原始 events 备份到 cat_memory.json


Turn 15（压缩后继续）:

  runner.run_async() → ADK 看到的 session.events 已经是裁剪后的
  模型看到: System Prompt + M摘要 + 最近20个原始Event + 用户新消息
  ≈ 高效上下文，注意力集中
```

### 8.6 这次不做的事情

- ❌ 不实现 `compress()` 每轮自动压缩（那是 Auto 模式的事）
- ❌ 不实现 MetaSupervisor（那是 Auto/Fusion 模式的事）
- ❌ 不实现快照存储和 `retrieve_snapshot`（那是现有架构方案的事）
- ❌ 不实现 9 种内容类型分类（同上）
- ❌ 不实现 `build_messages()` 接管上下文组装——CAT 模式下历史本就在 session.events 中自然累积，压缩时裁剪 events 即可
- ❌ 不实现策略运行时切换（启动时选定，一个会话内不变）

### 8.7 与后续模式的兼容性

CAT 模式建立的基础设施可直接用于后续模式：

| CAT 产出 | Auto 模式复用 | Fusion 模式复用 |
|----------|:---:|:---:|
| `CatMemory` | → 演化为 `ContextManager` 基类 | → 直接复用 |
| `cat_tool.py` 的 `condense_context` | → 不注册（Auto 模式不暴露给模型） | → 直接复用 |
| `adk_inject.py` 的 `inject_memory_to_session` | → 每轮自动调用 | → 每轮自动调用 + condense_context 时强化 |
| `cat_memory.json` 持久化 | → 格式扩展为 PersistentNotes | → 直接复用 |
| `PressureMonitor` | → 升级为三级分级响应 | → 直接复用 |
