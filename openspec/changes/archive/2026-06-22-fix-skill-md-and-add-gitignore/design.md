## Context

当前项目是 Google ADK Skills 演示项目，包含两个 Skill（chinese-poet、story-teller）。项目尚处于早期演示阶段，基础工程配置不完善。

两个待解决问题都很简单、低风险，不需要复杂的架构决策。

## Goals / Non-Goals

**Goals:**
- 移除 `skills/chinese-poet/SKILL.md` 中重复的格律约束段落和重复的 Step 4
- 创建覆盖 Python + Node.js 双栈项目的 `.gitignore`

**Non-Goals:**
- 不修改其他 SKILL.md 文件（story-teller 无重复问题）
- 不重构 Agent 或 run.py
- 不引入 pre-commit hook 等 Git 工作流自动化

## Decisions

### Decision 1: 直接编辑 vs 重写 SKILL.md
选择 **直接编辑删除重复段落**，而非完整重写。

**理由**: 改动范围最小、风险最低。需要删除的重复内容精确可定位：
- 第 35-42 行：与第 26-31 行重复的格律约束段落
- 第 44-47 行：与第 33-37 行重复的 Step 4 定义

### Decision 2: .gitignore 来源
选择 **GitHub 官方 Python.gitignore + Node.gitignore 模板合并**，并根据项目实际情况裁剪。

**理由**: GitHub 官方模板经过广泛验证，覆盖全面。手动拼凑容易遗漏。

**需要忽略的文件/目录**:
- Python: `__pycache__/`、`*.pyc`、`venv/`、`.env`
- Node.js: `node_modules/`
- IDE: `.vscode/`（仅工作区设置）、`.idea/`
- OS: `Thumbs.db`、`.DS_Store`

## Risks / Trade-offs

- 无风险。两个变更均为纯文件编辑/创建，不影响运行时代码
