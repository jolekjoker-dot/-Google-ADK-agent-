# 项目目录结构

```
google_adk/
├── run.py                        # 启动入口（薄入口，仅 import + asyncio.run）
├── src/                          # 源代码
│   ├── __init__.py               # 包初始化
│   ├── agent.py                  # Agent 定义（模型、Skills、指令）
│   ├── config.py                 # 项目配置（模型名、路径等）
│   └── utils/                    # 工具模块
│       ├── __init__.py
│       └── colors.py             # ANSI 颜色代码
├── skills/                       # Skill 资源目录
│   ├── chinese-poet/             # 中国古典诗词创作
│   │   ├── SKILL.md              # 技能定义（frontmatter + 操作步骤）
│   │   ├── references/           # 参考资源（L3 层）
│   │   │   └── poetry-styles.md  # 格律指南
│   │   └── scripts/              # 可执行脚本（L3 层）
│   │       └── format_poem.py    # 格式化工具
│   └── story-teller/             # 故事创作
│       └── SKILL.md              # 技能定义
├── openspec/                     # OpenSpec 规范文档
│   ├── specs/                    # 主规范库（当前项目的真理之源）
│   └── changes/                  # 变更工作区
│       └── archive/              # 已归档的变更
├── conversations/                # 对话日志（待实现）
│   └── YYYY-MM-DD/              # 按日期分组
│       └── turn_NNN.json         # OpenAI 格式的 turn 记录
├── requirements.txt              # Python 依赖
├── .env                          # 环境变量（API keys 等）
├── .gitignore                    # Git 忽略规则
├── CLAUDE.md                     # 项目规则（OpenSpec 工作流等）
└── ADK_Skills_流程说明.md        # ADK 框架 Skill 工作流详解
```

## 目录职责

| 目录/文件 | 职责 | 修改频率 |
|-----------|------|----------|
| `run.py` | 启动入口，最小化逻辑 | 极少 |
| `src/` | 所有 Python 源码 | 经常 |
| `src/config.py` | 集中管理可配置项 | 偶尔 |
| `src/utils/` | 与业务无关的通用工具 | 偶尔 |
| `skills/` | Skill 资源（SKILL.md + references + scripts） | 经常 |
| `openspec/specs/` | 已完成功能的规范文档 | 每次 archive 时更新 |
| `openspec/changes/` | 进行中的变更 | 每次新功能时创建 |
| `conversations/` | 对话日志（OpenAI 格式 JSON） | 每次交互时写入 |

## 设计原则

1. **源码入 `src/`**：除启动入口外，所有 `.py` 文件统一放在 `src/` 下
2. **资源不入 `src/`**：`skills/`、`openspec/`、`conversations/` 是资源/数据，不属于源码
3. **配置集中**：可配置项统一在 `src/config.py` 管理，不硬编码
4. **入口最小化**：`run.py` 只做 import 和启动，不含业务逻辑
5. **保持 `python run.py` 启动**：启动方式不随目录结构调整而改变
