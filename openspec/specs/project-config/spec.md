## ADDED Requirements

### Requirement: 项目必须包含 .gitignore 文件
项目根目录 SHALL 包含一个 `.gitignore` 文件，用于排除不应纳入版本控制的生成文件、环境文件和依赖目录。

#### Scenario: Python 生成文件被忽略
- **WHEN** 项目目录中存在 `__pycache__/`、`*.pyc`、`*.pyo` 文件
- **THEN** Git 不跟踪这些文件

#### Scenario: 虚拟环境目录被忽略
- **WHEN** 项目目录中存在 `venv/` 目录
- **THEN** Git 不跟踪虚拟环境中的任何文件

#### Scenario: Node.js 依赖目录被忽略
- **WHEN** 项目目录中存在 `node_modules/` 目录
- **THEN** Git 不跟踪 npm 依赖文件

#### Scenario: 环境变量文件被忽略
- **WHEN** 项目根目录存在 `.env` 文件
- **THEN** Git 不跟踪该文件，防止敏感信息泄露

#### Scenario: IDE 和操作系统文件被忽略
- **WHEN** 项目目录中存在 `.vscode/`、`.idea/`、`Thumbs.db` 等文件
- **THEN** Git 不跟踪这些 IDE 和系统生成文件
