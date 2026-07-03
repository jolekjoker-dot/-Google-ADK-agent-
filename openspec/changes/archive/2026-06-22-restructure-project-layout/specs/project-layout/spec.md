## ADDED Requirements

### Requirement: 源码目录结构
项目 SHALL 使用 `src/` 目录存放所有源代码文件，根目录仅保留启动入口和配置文件。

#### Scenario: Agent 定义文件位置
- **WHEN** 查看项目源码结构
- **THEN** `agent.py` MUST 位于 `src/agent.py`，而非根目录

#### Scenario: 配置模块位置
- **WHEN** 查看项目源码结构
- **THEN** `config.py` MUST 位于 `src/config.py`，包含模型名、Skills 路径等配置

#### Scenario: 工具模块位置
- **WHEN** 查看项目源码结构
- **THEN** `utils/colors.py` MUST 位于 `src/utils/colors.py`，包含 ANSI 颜色类定义

#### Scenario: 包初始化文件
- **WHEN** 创建 `src/` 和 `src/utils/` 目录
- **THEN** 每个目录 MUST 包含 `__init__.py` 文件，使其成为 Python 包

### Requirement: 启动入口保持不变
项目 SHALL 保持 `python run.py` 作为启动方式，根目录保留 `run.py` 作为薄入口。

#### Scenario: 启动命令不变
- **WHEN** 用户在根目录执行 `python run.py`
- **THEN** 程序 MUST 正常启动，行为与重构前完全一致

#### Scenario: 入口文件职责单一
- **WHEN** 查看根目录 `run.py`
- **THEN** 该文件 MUST 仅包含 import 语句和 `asyncio.run()` 调用，不包含业务逻辑

### Requirement: Import 路径规范化
项目 SHALL 使用相对于 `src/` 的 import 路径，确保模块引用清晰。

#### Scenario: 从入口引用 Agent
- **WHEN** `run.py` 需要导入 `root_agent`
- **THEN** 必须使用 `from src.agent import root_agent`，而非 `from agent import root_agent`

#### Scenario: 从 Agent 引用配置
- **WHEN** `src/agent.py` 需要导入配置
- **THEN** 必须使用 `from src.config import Settings`，而非硬编码值

#### Scenario: 从入口引用工具
- **WHEN** `run.py` 需要导入颜色类
- **THEN** 必须使用 `from src.utils.colors import Colors`

### Requirement: 虚拟环境清理
项目 SHALL 仅保留一个虚拟环境目录，删除冗余的虚拟环境。

#### Scenario: 确认保留哪个虚拟环境
- **WHEN** 检查项目中的虚拟环境目录
- **THEN** MUST 保留 `venv/`，删除 `google_adk/`（如果它也是虚拟环境）

#### Scenario: 删除前验证
- **WHEN** 删除 `google_adk/` 目录
- **THEN** MUST 先确认该目录确实是虚拟环境结构（包含 pyvenv.cfg），且 `venv/` 已包含所有必要依赖

### Requirement: 资源目录保持不变
项目 SHALL 保持 `skills/`、`openspec/`、配置文件在根目录，不移动这些非源码资源。

#### Scenario: Skills 目录位置
- **WHEN** 查看项目结构
- **THEN** `skills/` 目录 MUST 仍在根目录，未被移入 `src/`

#### Scenario: OpenSpec 目录位置
- **WHEN** 查看项目结构
- **THEN** `openspec/` 目录 MUST 仍在根目录，规范文件不受影响

#### Scenario: 配置文件位置
- **WHEN** 查看项目结构
- **THEN** `.env`、`.gitignore`、`requirements.txt` MUST 仍在根目录
