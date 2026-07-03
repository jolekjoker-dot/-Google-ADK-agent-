## Context

当前项目是 Google ADK Skills 演示项目，包含两个 Skill（chinese-poet、story-teller）。项目处于早期阶段，源码文件散落在根目录，缺乏分层结构。随着功能增加（日志、上下文管理、工具函数），这种扁平结构会变得难以维护。

项目当前有两个虚拟环境（`venv/` 和 `google_adk/`），需要清理冗余。

## Goals / Non-Goals

**Goals:**
- 建立清晰的 `src/` 分层结构，将源码从根目录移入
- 提取硬编码配置到 `config.py`
- 拆分 `run.py` 中的 ANSI 颜色工具类到 `utils/colors.py`
- 保留根目录的 `run.py` 作为薄入口（保持 `python run.py` 启动方式不变）
- 删除冗余的 `google_adk/` 虚拟环境

**Non-Goals:**
- 不引入包管理工具（如 Poetry、uv）
- 不添加测试框架
- 不修改 Skill 目录结构（`skills/` 已经是规范的）
- 不添加日志或上下文压缩功能（这些是后续 change）

## Decisions

### Decision 1: 使用 `src/` 目录而非 `app/` 或 `lib/`

选择 **`src/`** 作为源码目录。

**理由**: 
- Python 社区最常用的约定之一
- 与 `src/agent.py` 这种路径直观，一看就知道是源码
- 与 `skills/`（资源）、`openspec/`（规范）形成清晰的分层

**备选方案**:
- `app/`: 更偏向 Web 应用，不适合 CLI 工具
- `lib/`: 更像库，不适合可执行程序
- `package/`: 太通用，无信息量

### Decision 2: `run.py` 保留在根目录作为薄入口

**理由**: 
- 用户习惯 `python run.py` 启动，不改命令
- 根目录保留一个入口文件，其他源码移入 `src/`
- `run.py` 只做：import + asyncio.run()

**备选方案**:
- 移入 `src/main.py`：需要改启动命令为 `python -m src.main`，破坏用户习惯
- 完全删除 `run.py`：无法快速启动

### Decision 3: 配置提取到 `config.py`，使用 dataclass

**理由**: 
- dataclass 比 dict 更结构化，IDE 有类型提示
- 比环境变量更简单，不需要 `.env` 解析
- 后续如需从 `.env` 读取，只需改 `config.py` 一处

**备选方案**:
- Pydantic Settings：功能强但引入新依赖
- 纯环境变量：简单但类型提示弱

### Decision 4: 删除 `google_adk/` 虚拟环境

**理由**: 
- 项目已有 `venv/`，两个虚拟环境冗余
- `google_adk/` 看起来是早期误创建的
- 删除前检查是否被使用

**Mitigation**: 先确认 `venv/` 包含所有依赖，再删除 `google_adk/`

## Risks / Trade-offs

- **风险**: 移入 `src/` 后 import 路径变化，可能破坏现有代码  
  → **缓解**: 仔细检查所有 import，确保 `from src.agent import root_agent` 正确

- **风险**: 删除 `google_adk/` 可能影响某些依赖  
  → **缓解**: 先列出 `google_adk/` 内容，确认无用户数据再删除

- **取舍**: 保持 `run.py` 在根目录 vs 完全移入 `src/`  
  → 选择前者，因为用户习惯优先
