## Why

项目当前存在两个基础性问题：① `skills/chinese-poet/SKILL.md` 中存在重复段落（格律约束 + Step 4 定义写了两次），浪费模型 token 且可能导致模型困惑；② 项目缺少 `.gitignore` 文件，`venv/`、`node_modules/`、`__pycache__/`、`.env` 等敏感/生成文件有被误提交的风险。这两个都是低风险、高收益的修复，应优先处理。

## What Changes

- 移除 `skills/chinese-poet/SKILL.md` 中重复的格律约束段落和重复的 Step 4 定义
- 新建 `.gitignore` 文件，忽略 Python 和 Node.js 项目常见的生成/敏感文件

## Capabilities

### New Capabilities

- `skill-quality`: SKILL.md 文件质量标准——确保 Skill 定义文件无重复内容、格式正确、token 使用高效
- `project-config`: 项目工程化配置——包含 `.gitignore`、`.env` 管理等基础工程规范

### Modified Capabilities

（无——`openspec/specs/` 当前为空，尚无已有能力）

## Impact

- 影响文件：`skills/chinese-poet/SKILL.md`、`.gitignore`（新建）
- 无 API 变更、无依赖变更、无破坏性改动
- 正向影响：减少每次调用 chinese-poet Skill 时的 token 消耗（移除 ~200 字符重复内容）
