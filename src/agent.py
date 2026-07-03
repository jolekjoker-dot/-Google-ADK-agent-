"""
agent.py — 诗词助手 Agent 定义

Skills 的完整加载流程：
L1: SKILL.md 的 name + description → 自动注入 system prompt
L2: SKILL.md 的正文 instructions    → Agent 调用 load_skill() 时加载
L3: references/ 和 scripts/         → Agent 按需调用工具加载
"""

from google.adk import Agent
from google.adk.skills import load_skill_from_dir
from google.adk.tools.skill_toolset import SkillToolset
from google.adk.code_executors import UnsafeLocalCodeExecutor
from google.adk.models import LiteLlm
from src.config import settings


# ============================================================
# Step 1: 从磁盘加载所有 Skills
# ============================================================

skills = [
    load_skill_from_dir(d)
    for d in sorted(settings.SKILLS_DIR.iterdir())
    if d.is_dir() and (d / "SKILL.md").exists()
]

print(f"[agent.py] 已加载 {len(skills)} 个 Skill:")
for s in skills:
    print(f"  - {s.frontmatter.name}: {s.frontmatter.description}")


# ============================================================
# Step 2: 创建 SkillToolset（桥梁层）
# ============================================================

skill_toolset = SkillToolset(
    skills=skills,
    code_executor=UnsafeLocalCodeExecutor(),
)


# ============================================================
# Step 3: 定义 Agent
# ============================================================

root_agent = Agent(
    name="poetry_master",
    model=LiteLlm(model=settings.MODEL_NAME),
    instruction="""你是一位才华横溢的诗词大师，专门创作中国古典诗词。

## 你的能力

你拥有诗词创作技能。当用户请你创作诗词时：

1. 使用 list_skills 查看可用技能
2. 调用 load_skill("chinese-poet") 获取完整的创作指南
3. **严格按照技能指令中的步骤执行**：
    - 确认创作需求
    - 调用 load_skill_resource 加载风格参考
    - 创作完成后调用 run_skill_script 格式化输出
    - 最后给出注释和赏析

## 注意事项

- 如果用户没有明确指定体裁，主动询问
- 创作时严格遵守格律规则
- 保持古典文人的风度和气质
- 用中文交流""",
    tools=[skill_toolset],
)
