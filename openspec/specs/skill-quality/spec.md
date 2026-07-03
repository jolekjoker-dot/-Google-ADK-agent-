## ADDED Requirements

### Requirement: SKILL.md 文件不得包含重复内容
SKILL.md 文件中的每一段指导内容 SHALL 只出现一次。任何段落、步骤定义或约束说明的重复均视为不合规，必须在发现后移除。

#### Scenario: 格律约束段落重复
- **WHEN** 检查 `skills/chinese-poet/SKILL.md` 的 Step 3 和 Step 4 区域
- **THEN** 格律约束段落（"根据参考文件中的格律要求进行创作"）只在 Step 3 中出现一次，Step 4 区域不再重复该内容

#### Scenario: 步骤标题重复
- **WHEN** 检查 `skills/chinese-poet/SKILL.md` 的步骤列表
- **THEN** "Step 4：格式化输出" 标题只出现一次，不存在两个 Step 4 定义

### Requirement: SKILL.md 内容应当简洁紧凑
SKILL.md 正文 SHALL 仅包含该技能的操作步骤和指导，不应包含与 Skill 核心逻辑无关的冗余文本，以最小化模型上下文消耗。

#### Scenario: Token 消耗优化
- **WHEN** 加载 chinese-poet Skill 的完整 L2 指令
- **THEN** 正文总字符数相比修复前减少至少 150 个字符（约减少 10%）
