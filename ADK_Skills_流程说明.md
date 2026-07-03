# Google ADK Skills 完整流程

从启动到 Agent 回复 — 全链路追踪

---

## 阶段 0：启动初始化（用户执行 `python run.py`）

### src/agent.py 执行

1. `load_skill_from_dir("skills/chinese-poet/")`
   - 解析 SKILL.md → Frontmatter(name, description) → 存入内存
   - 解析 SKILL.md → 正文 instructions → 存入内存
   - 索引 references/ 和 scripts/ → 文件路径 → 存入内存

2. `load_skill_from_dir("skills/story-teller/")` → 同上

3. `SkillToolset(skills=[chinese-poet, story-teller], code_executor=UnsafeLocalCodeExecutor())`
   - 注册 5 个工具: list_skills / search_skills / load_skill / load_skill_resource / run_skill_script
   - 注册钩子: process_llm_request() — 每次调LLM前自动触发

4. `Agent(name="poetry_master", model=LiteLlm("openai/mimo-v2.5"), instruction="你是诗词大师...", tools=[skill_toolset])`
   - L1/L2/L3 数据全在内存，尚未注入模型

### run.py 执行

```
InMemoryRunner(agent=root_agent, app_name="poetry_story_app")
  ├─ 内部 new InMemorySessionService() → runner.session_service
  └─ 内部 new InMemoryMemoryService()

runner.session_service.create_session(...)
  → session.id = "..."

print_banner()  → 显示欢迎界面
input("👤 你: ") → 等待用户输入
```

---

## ADK 内部循环（base_llm_flow.py）

```python
while True:
    process_llm_request()    # ← L1 自动注入
    response = call_llm()    # ← 调模型
    if response 含 function_call:
        执行工具 → 结果加入历史 → continue
    if response 含 text:
        yield 文本 → break
```

---

## 阶段 1：第 1 次调用 LLM — 模型决定用哪个 Skill

### ADK process_llm_request() → 拼接 system_instruction

```
"你是才华横溢的诗词大师..."                     ← src/agent.py

How to Use Skills:
1. 当用户查询匹配某个技能领域时，使用 list_skills
2. 使用 load_skill(name) 读取完整指令
3. 按技能指令逐步执行

<available_skills>                              ← L1 自动注入
  <skill>
    <name>chinese-poet</name>
    <description>中国古典诗词创作技能...</description>
  </skill>
  <skill>
    <name>story-teller</name>
    <description>故事创作技能...</description>
  </skill>
</available_skills>
```

### 流程

```
→ 发送给模型: system + messages[{user:"写一首关于月亮的诗"}]

← 模型返回: function_call
    name: "list_skills"
    args: {}
    💭 "用户要写诗，我先看看有什么技能可以用..."

→ 🔧 [调用工具] → list_skills()

ADK ListSkillsTool 执行: 返回技能列表 XML

← 📨 [工具返回] ← list_skills: <available_skills>...

消息历史: [user_msg, function_call, function_response]
→ 继续循环 (response 含 function_call，不 break)
```

---

## 阶段 2：第 2 次调用 LLM — 加载 L2 Skill 完整指令

### 流程

```
ADK process_llm_request() → system_instruction 同上（不变）

messages 现在包含:
  ① user:         "写一首关于月亮的诗"
  ② function_call:     list_skills()
  ③ function_response: <available_skills> XML

→ 发送给模型

← 模型返回: function_call
    name: "load_skill"
    args: {"skill_name": "chinese-poet"}
    💭 "月亮→诗歌，chinese-poet 匹配！让我加载完整指令..."

→ 🔧 [调用工具] → load_skill("chinese-poet")

ADK LoadSkillTool 执行:
  ① 记录 state["_adk_activated_skill_poetry_master"] = "chinese-poet"
  ② 返回 SKILL.md 完整正文（L2 指令注入到上下文）

← 📨 [工具返回] ← load_skill:
     "# 中国古典诗词创作技能
      Step 1：明确创作需求
      Step 2：查阅风格参考（重要！）
      Step 3：创作诗词
      Step 4：格式化输出
      Step 5：提供注释和赏析"

消息历史: [user_msg, call₁, resp₁, call₂, resp₂(SKILL.md全文)]
→ 继续循环
```

---

## 阶段 3：第 3 次调用 LLM — 加载 L3 风格参考

### 流程

```
messages 包含 SKILL.md 全文

模型读到:
  "Step 2：查阅风格参考（重要！）
   在创作之前，必须先调用 load_skill_resource 工具
   加载 references/poetry-styles.md"

→ 发送给模型

← 模型返回: function_call
    name: "load_skill_resource"
    args: {
      "skill_name": "chinese-poet",
      "resource_path": "references/poetry-styles.md"
    }
    💭 "指令说必须先加载风格参考，我来调..."

→ 🔧 [调用工具] → load_skill_resource(...)

ADK LoadSkillResourceTool 执行:
  读取 skills/chinese-poet/references/poetry-styles.md
  → 返回格律指南全文（L3 注入）

← 📨 [工具返回] ← load_skill_resource:
     "# 中国古典诗词风格参考指南
      五言绝句格律...七言绝句格律...押韵规则..."

消息历史: [...之前的, call₃, resp₃(格律指南)]
→ 继续循环
```

---

## 阶段 4：第 4 次调用 LLM — 执行脚本格式化

### 流程

```
模型上下文现在有:
  ① 用户需求（"写一首关于月亮的诗"）
  ② L2 技能指令（Step 1→5 完整步骤）
  ③ L3 格律参考（五言/七言绝句、押韵规则）

模型按照指令执行:
  Step 1: ✅ 需求明确（主题=月亮，体裁=七言绝句）
  Step 2: ✅ 已加载格律参考
  Step 3: ✅ 创作七言绝句，遵守平仄规则
  Step 4: ✅ 需要调 run_skill_script 格式化

→ 返回 function_call:
    name: "run_skill_script"
    args: {"skill_name": "chinese-poet",
           "script_path": "scripts/format_poem.py"}

→ 🔧 [调用工具] → run_skill_script(...)

ADK RunSkillScriptTool 执行:
  echo "明月几时有..." | python format_poem.py
  → 返回 JSON: {formatted: "┌─...─┐\n│ 明月...│\n└─...─┘", ...}

← 📨 [工具返回] ← run_skill_script: {"formatted": "┌...

消息历史: [...之前的, call₄, resp₄(格式化的诗)]
→ 继续循环
```

---

## 阶段 5：第 5 次调用 LLM — 最终回复

### 流程

```
模型已有: 格律参考、创作完成、格式化输出
还需要完成 Step 5: 注释和赏析

→ 发送给模型

← 模型返回: text（无 function_call）

    🤖 "为您创作的咏月七言绝句如下：

         月夜思
         清辉万里照人寰，玉镜高悬碧落间。
         欲问嫦娥何处去，桂花香里泪潸潸。

         注释：清辉 - 月光...
         赏析：本诗以明月起兴..."

ADK 判断: text 不含 function_call → break → 结束循环

→ 🤖 助手: "为您创作的咏月七言绝句如下..."
→ 换行
→ input("👤 你: ") → 等待下一轮用户输入
```

---

## 文件与责任对照

| 你写的 | ADK 框架 | 模型 |
|--------|---------|------|
| SKILL.md → 解析为 L1/L2/L3 元数据 | SkillToolset.process_llm_request() → L1 自动注入 | 判断用哪个 Skill |
| references/ → 索引为 L3 资源路径 | SkillToolset 工具: list_skills / load_skill / load_skill_resource / run_skill_script | 决定何时调工具 |
| scripts/ → 索引为 L3 脚本路径 | base_llm_flow.py: while True (调LLM→执行工具→加入历史→继续/退出) | 按指令 Step 推进 |
| src/agent.py → 组装 Agent + SkillToolset | Runner 管理会话和执行 | 创作内容 |
| run.py → 消费 runner.run_async() 事件流 | — | — |

---

## 事件类型 × 展示标签 × 责任方

| 事件类型 | 展示标签 | 谁产出 | 谁展示 |
|---------|---------|-------|-------|
| function_call | 🔧 [调用工具] | 模型 | run.py |
| function_response | 📨 [工具返回] | ADK 工具 | run.py |
| text | 🤖 助手 | 模型 | run.py |
| executable_code | 💻 [执行代码] | 模型 | run.py |
| code_execution_result | 📊 [代码结果] | 代码执行器 | run.py |

### 提示词层面

| 层级 | 谁写 | 谁注入 | 何时注入 | 模型看到什么 |
|------|------|--------|---------|-------------|
| L1 | 你写 frontmatter | ADK process_llm_request() | 每次调 LLM 前 | name + description |
| L2 | 你写 SKILL.md 正文 | ADK LoadSkillTool | Agent 调 load_skill 后 | 完整操作步骤 |
| L3 | 你写 references/scripts | ADK Resource/ScriptTool | Agent 按指令调用后 | 格律规则/格式化输出 |

---

## 一句话总结

ADK 是舞台和道具（循环+工具），模型是演员（决策+执行），run.py 是字幕机（展示）。

---

## 补充 1：大模型如何判断使用哪个 Skill？

**核心答案：靠语义匹配，不靠规则路由。** 没有任何硬编码的 `if 诗词 → chinese-poet` 逻辑。

### 模型"看"到了什么

每次调 LLM，ADK 自动在 system prompt 末尾拼接：

```xml
<available_skills>
  <skill>
    <name>chinese-poet</name>
    <description>中国古典诗词创作技能，支持五言绝句、七言绝句、宋词等多种体裁</description>
  </skill>
  <skill>
    <name>story-teller</name>
    <description>故事创作技能，根据用户给出的主题、风格和篇幅要求，创作精彩的短篇故事或寓言</description>
  </skill>
</available_skills>
```

同时还有一个固定模板告诉模型怎么用这些技能：

```
How to Use Skills:
1. 当用户查询匹配某个技能领域时，使用 list_skills
2. 使用 load_skill(name) 读取完整指令
3. 按技能指令逐步执行
```

### 判断过程（模型内部推理）

```
用户说："写一首关于月亮的诗"
            │
            ▼
┌─────────────────────────────────────────────┐
│  模型将用户输入 与 每个 Skill 的 description   │
│  做语义相似度比较：                            │
│                                              │
│  用户: "写一首关于月亮的诗"                     │
│    vs                                        │
│  chinese-poet: "中国古典诗词创作技能..."       │
│    → 语义匹配度: ██████████ 高                │
│                                              │
│  用户: "写一首关于月亮的诗"                     │
│    vs                                        │
│  story-teller: "故事创作技能..."               │
│    → 语义匹配度: ██░░░░░░░░ 低                │
│                                              │
│  结论: chinese-poet 最匹配                    │
│  动作: 调用 load_skill("chinese-poet")        │
└─────────────────────────────────────────────┘
```

这不是 ADK 写的 if-else，是模型基于训练时学到的语义理解能力自己判断的。

### 三种常见行为模式

| 模式 | 行为 | 对应输出 |
|------|------|---------|
| **谨慎型** | 先调 `list_skills` 确认有什么技能，再选 | `🔧 list_skills → 📨 技能列表 → 🔧 load_skill` |
| **自信型** | 看描述直接匹配，一步到位 | `🔧 load_skill("chinese-poet")` |
| **搜索型** | 不确定时调 `search_skills("关键词")` 搜索 | `🔧 search_skills("诗词") → 🔧 load_skill` |

实际运行中通常是"谨慎型"——先 `list_skills` 再 `load_skill`。

### 关键：ADK 没写路由逻辑

```
传统做法（需要你写代码）:
  if "诗" in user_input:
      use_skill("chinese-poet")
  elif "故事" in user_input:
      use_skill("story-teller")

ADK 做法（模型自己判断）:
  模型读完 description → 自己决定哪个匹配
```

### 优缺点

| 优点 | 风险 |
|------|------|
| 不用写路由规则，加新 Skill 自动生效 | 模型可能选错（description 写太像时） |
| 模型能处理模糊请求（"给我来点有意境的"） | 模型可能调 `list_skills` 浪费一轮 |
| description 写得越好，匹配越准 | 弱模型可能判断不准 |

### 优化匹配的建议

description 写清楚三要素：**做什么、输入什么、输出什么**，模型就能精准匹配。

```yaml
# ❌ 太模糊
description: 一个帮助创作的技能

# ✅ 清晰具体
description: 中国古典诗词创作技能，支持五言绝句、七言绝句、宋词等多种体裁，
             根据用户指定的主题和风格创作符合格律的诗词
```

---

## 补充 2：Skills 正文的加载 — 函数加载 vs Tool 加载

两个"加载"含义不同，要分开说。

### 内存加载：使用函数，启动时一次性完成

```python
# src/agent.py 第 13 行 — 这是函数调用，不是 Tool
from google.adk.skills import load_skill_from_dir

skills = [
    load_skill_from_dir(d)    # ← 函数，python run.py 时就执行
    for d in sorted(SKILLS_DIR.iterdir())
    if d.is_dir() and (d / "SKILL.md").exists()
]
```

`load_skill_from_dir()` 做的事：

```
读取 SKILL.md 文件
    │
    ├─ 解析 frontmatter → 存到 Skill.frontmatter       （内存中）
    ├─ 读取正文全文   → 存到 Skill.instructions        （内存中）
    └─ 索引子目录     → 存到 Skill.resources           （内存中）

全部存在 models.Skill 对象里，挂在 skill_toolset._skills 这个字典上
```

**此时 Agent 还没启动，模型还没被调用，但 `skills/chinese-poet/SKILL.md` 全文已经在 Python 进程内存里了。**

### 上下文注入：使用 Tool，运行时按需调用

```
内存里已有： Skill.instructions = "你是一位精通中国古典诗词的诗人..."
                                    ↑
                         模型还看不到这段文字
                                    ↑
              只有模型调了 load_skill Tool 才会注入上下文
```

```
模型决策 → 调用 Tool: load_skill("chinese-poet")
                         │
                         ▼
              ADK LoadSkillTool.__call__():
                  return self._skills["chinese-poet"].instructions
                         │
                         ▼
              模型上下文: "你是一位精通中国古典诗词的诗人..."
                         │
              这段文字现在是对话历史的一部分了
```

### 对比

| | 怎么触发 | 谁触发 | 时机 | 做了什么 |
|------|---------|-------|------|---------|
| **内存加载** | `load_skill_from_dir()` 函数 | 你的 `src/agent.py` | `python run.py` 启动时，一次性 | 读磁盘文件 → 存 Python 对象 |
| **上下文注入** | `load_skill` Tool | 模型决定 | 运行中，按需 | 从内存取出 → 返回给模型 |

### 一张图总结

```
python run.py 启动
    │
    ▼
src/agent.py 执行
    │
    ├── load_skill_from_dir()  ← 函数，读磁盘
    │   └── skills/chinese-poet/SKILL.md → 内存中的 Skill 对象
    │
    ├── SkillToolset(skills=[...])  ← 把 Skill 对象包进工具
    │
    └── Agent(tools=[skill_toolset])  ← 绑定

模型仍未看到任何 Skill 内容 ← 模型此时不知道有什么技能
    │
    │  (ADK process_llm_request 自动注入 L1 描述)
    ▼
模型看到 <available_skills>  ← 模型知道了"有哪些技能"
    │
    │  模型决定调用 load_skill Tool
    ▼
LoadSkillTool 从内存取 instructions → 返回给模型  ← 模型看到了完整指令
```

**一句话：`load_skill_from_dir()` 是 Python 函数，启动时把文件读到内存。`load_skill` 是 ADK Tool，运行时把内存里的内容注入给模型。两者名字像，但一个是磁盘→内存，一个是内存→模型上下文。**

---

## 补充 3：识别到对应 Skill 后，如何进行全文加载？

### 完整链路

#### 第 1 步：模型发出 function_call

模型根据 L1 的 description 判断 `chinese-poet` 匹配，返回：

```json
{
  "function_call": {
    "name": "load_skill",
    "args": {
      "skill_name": "chinese-poet"
    }
  }
}
```

#### 第 2 步：ADK 内部循环匹配到 LoadSkillTool

ADK 的 `base_llm_flow.py` 循环收到这个 function_call，去 Agent 的工具列表里找 `name == "load_skill"` 的工具，找到 `LoadSkillTool` 实例。

#### 第 3 步：LoadSkillTool.__call__() 执行

从内存字典里按名字取出 Skill 对象，返回 `instructions`：

```python
# ADK 源码 skill_toolset.py — LoadSkillTool 内部逻辑
class LoadSkillTool(BaseTool):

    async def __call__(self, skill_name: str, tool_context) -> dict:
        # ① 从内存字典取出 Skill 对象
        #    这个字典在 src/agent.py 启动时由 SkillToolset.__init__() 构建
        skill = self._skills.get(skill_name)

        if skill is None:
            return {"error": f"Skill '{skill_name}' not found"}

        # ② 记录激活状态
        tool_context.state[f"_adk_activated_skill_{agent_name}"] = skill_name

        # ③ 返回 SKILL.md 全文
        return {
            "skill_name": skill_name,
            "instructions": skill.instructions,   # ← SKILL.md 正文
        }
```

#### 第 4 步：结果变成 function_response，加入对话历史

```python
# ADK 内部循环
response = await load_skill_tool(function_call.args)

# 构造 function_response 消息
messages.append({
    "role": "tool",
    "function_response": {
        "name": "load_skill",
        "response": {
            "skill_name": "chinese-poet",
            "instructions": "# 中国古典诗词创作技能\n\n你是一位精通..."  # ← 全文
        }
    }
})
```

#### 第 5 步：下一轮调 LLM 时，全文在上下文里

```
system_instruction（不变）: "你是诗词大师...<available_skills>..."

messages:
  ① user: "写一首关于月亮的诗"
  ② assistant: function_call → load_skill("chinese-poet")
  ③ tool: function_response → {
       "instructions": "# 中国古典诗词创作技能
                         Step 1: 明确创作需求
                         Step 2: 查阅风格参考
                         Step 3: 创作诗词
                         Step 4: 格式化输出
                         Step 5: 提供注释和赏析"
     }
```

模型下一次推理时，就能"读"到这段全文，并按 Step 1→5 执行。

### 链路图

```
模型: function_call → load_skill("chinese-poet")
        │
        ▼
┌───────────────────────────────────────────────┐
│  ADK base_llm_flow.py                        │
│                                               │
│  匹配工具: func_name == "load_skill" ?        │
│            → 找到 LoadSkillTool               │
│                                               │
│  执行: skill = self._skills["chinese-poet"]   │
│           ↑                                   │
│           这个字典在 src/agent.py 启动时就构建好了  │
│                                               │
│  返回: skill.instructions                     │
│           ↑                                   │
│           "你是一位精通中国古典诗词的诗人..."   │
│                                               │
│  包装: function_response(name="load_skill",   │
│          response={instructions: "..."})       │
│                                               │
│  加入历史: messages.append(function_response)  │
└───────────────────────┬───────────────────────┘
                        │
                        ▼
┌───────────────────────────────────────────────┐
│  下一轮调 LLM                                  │
│                                               │
│  messages = [                                 │
│    user_msg,                                  │
│    function_call,                             │
│    function_response { instructions: 全文 }   │  ← 模型现在能看到了
│  ]                                            │
│                                               │
│  模型: "Step 1 让我确认需求...                 │
│         Step 2 让我加载风格参考..."            │
└───────────────────────────────────────────────┘
```

### 各环节责任

| 环节 | 谁做 | 数据从哪来 |
|------|------|-----------|
| 选哪个 Skill | 模型看 L1 description | system_instruction 里的 `<available_skills>` |
| 发出 load_skill 调用 | 模型 | 模型自己的判断 |
| 取出全文 | ADK LoadSkillTool | `skill_toolset._skills["chinese-poet"].instructions`（内存） |
| 注入上下文 | ADK 循环 | function_response 加入 messages |
| 看到全文 | 模型 | 下一轮 LLM 调用的 messages 里 |

---

## 补充 4：是按名称精确查找吗？

**对，就是精确的字典按键取值。**

```
模型调用: load_skill("chinese-poet")
                │
                │  参数 "chinese-poet" 就是 name
                ▼
┌──────────────────────────────────────┐
│  ADK 内部：                          │
│                                      │
│  self._skills["chinese-poet"]        │
│       ↑                  ↑          │
│       │                  │          │
│   内存字典           按 name 取       │
│                                      │
│  → 拿到 Skill 对象                    │
│  → 返回 skill.instructions（全文）    │
└──────────────────────────────────────┘
```

没有搜索、没有语义匹配、没有模糊查询，就是 **O(1) 的字典按键取值**。

三层 name 必须一致：

```
L1 的 <name>chinese-poet</name>    ← 模型看到的名字
SKILL.md 的 name: chinese-poet     ← SKILL.md 里写的 name
字典的 key "chinese-poet"          ← 内存查找用的 key
                 │
                 └── 三个必须一致，才能匹配上
```

---

## 补充 5：进入上下文历史后，下次使用不用重新加载

**是的。同一 Session 内，L2 全文只加载一次，后续模型直接从历史读取。**

### 原理

```
第一轮: "写诗" → load_skill → L2 进历史
第二轮: "再写一首" → 模型扫一眼历史 → L2 在 [3] → 直接用，不调 load_skill
第三轮: "换个风格" → 同上
...
```

只有**第一次**真正加载，后面全读历史。

### 是 ADK 拦截的吗？

**不是。** ADK 没有做任何去重拦截。是**模型自己看了历史后决定不调的**：

```
ADK 做了什么：
  ❌ 没记录 "chinese-poet 已加载"
  ❌ 没拦截 load_skill("chinese-poet") 的第二次调用
  ❌ 没做任何去重逻辑

模型做了什么：
  扫了一眼 messages → 看到 L2 全文在历史里 → 直接按 Step 1→5 执行
```

### 实际验证

从项目运行输出可验证：

```
第 1 次（加载 chinese-poet）：
  🔧 [调用工具] → list_skills({})
  🔧 [调用工具] → load_skill({'skill_name': 'chinese-poet'})   ← 加载了
  📨 [工具返回] ← load_skill: # 中国古典诗词创作技能...
  🔧 [调用工具] → load_skill_resource(...)
  ...

紧接着请求故事：
  🔧 [调用工具] → load_skill({'skill_name': 'story-teller'})   ← 只加载了 story-teller

  ↑ chinese-poet 没重新加载！因为历史里已经有了
```

### 限制

| 场景 | L2 还在吗 |
|------|:--:|
| 同一 Session 内，第 N 轮 | ✅ 在历史里 |
| 重启 `python run.py`（新 Session） | ❌ 历史清零，需重新加载 |
| 上下文窗口不够，最旧的消息被截断 | ❌ 被截掉后需重新加载 |

---

## 补充 6：L2 是同一份在历史里跟着走，不是重复注入

**不重新传新的一份，是同一份在历史里跟着走。**

### 关键区别

```
❌ 你以为的：
  第 1 次写诗 → 传 L2 全文
  第 2 次写诗 → 又从内存取 L2 → 再传一份新的

✅ 实际情况：
  第 1 次写诗 → load_skill → L2 进入 messages[3]
  第 2 次写诗 → 模型直接读 messages[3]，不调 load_skill
```

### 图示

```
第 1 次写诗（加载 Skill）：

messages = [
  [0] system          ← 每轮拼一次（大小固定，只有 L1）
  [1] user "写诗"
  [2] assistant(调 load_skill)
  [3] tool(L2 全文)    ← L2 在这里，一次性写入
  [4] assistant(调 resource)
  [5] tool(L3 格律)
  [6] assistant("明月几时有...")
]


第 2 次写诗（直接读历史）：

messages = [
  [0] system          ← 重新拼（只有 L1）
  [1] user "写诗"
  [2] assistant(调 load_skill)
  [3] tool(L2 全文)    ← 同一份！还是 [3]
  [4] assistant(调 resource)
  [5] tool(L3 格律)
  [6] assistant("明月几时有...")
  [7] user "再来一首边塞的"   ← 只加了这一条
  [8] assistant("好的，边塞如下...")
]

          ↑ L2 没有多出第二份，[3] 还是 [3]
```

### 本质

```
messages 是一个 Python 列表

第 1 次写诗：列表长度 = 7
第 2 次写诗：列表长度 = 9（多了 user + assistant 两条）
            但 [3] 那条 tool(L2) 一直在列表里

每次调模型，把这个列表全部发过去
→ L2 只写入过一次，但后续每轮请求都要带着它一起传输
→ 不是在每次请求前重新从内存取再塞一遍
```

### 一句话

> L2 只在第一次加载时写入 messages 一次，后续每轮请求把整个 messages 列表传过去，L2 跟着历史一起走——**一份内容，重复传输，不是重复注入。**
