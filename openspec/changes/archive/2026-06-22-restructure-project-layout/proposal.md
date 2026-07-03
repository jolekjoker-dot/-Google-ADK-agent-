## Why

当前项目源码文件（agent.py、run.py）散落在根目录，缺乏规范的目录分层。随着功能增加（日志、上下文管理、工具函数），根目录会变得拥挤，模块职责不清晰。采用业界标准的 `src/` 分层结构可以让项目可扩展性更好。

## What Changes

- 新建 `src/` 目录，将 Agent 定义和运行入口移入
- 新建 `src/config.py`，从 `agent.py` 中提取硬编码配置（模型名、Skills 路径）
- 新建 `src/utils/` 目录，将 ANSI 颜色类从 `run.py` 中拆出
- 保留根目录的 `run.py` 作为薄入口，仅做 import + asyncio.run()
- 删除冗余的 `google_adk/` venv 目录（保留 `venv/`）
- `skills/`、`openspec/`、`.gitignore`、`.env` 保持原位不动

## Capabilities

### New Capabilities

- `project-layout`: 项目目录结构规范——定义源码、配置、资源、虚拟环境的放置约定

### Modified Capabilities

（无现有能力需要修改）

## Impact

- **影响文件**: `agent.py` → `src/agent.py`，`run.py` 内容重写为薄入口，`src/config.py` 新建，`src/utils/colors.py` 新建
- **import 路径变化**: `from agent import root_agent` → `from src.agent import root_agent`
- **运行方式**: 保持 `python run.py` 不变（run.py 作为根目录薄入口代理）
- **无 API 变更、无依赖变更**
- **正向影响**: 为后续日志和上下文管理模块预留清晰的放置位置
