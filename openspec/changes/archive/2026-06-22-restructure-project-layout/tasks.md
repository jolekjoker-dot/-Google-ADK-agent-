## 1. 创建新目录结构

- [x] 1.1 创建 `src/` 目录和 `src/__init__.py` 文件
- [x] 1.2 创建 `src/utils/` 目录和 `src/utils/__init__.py` 文件
- [x] 1.3 创建 `src/config.py`，从 agent.py 提取硬编码配置（模型名、Skills 路径）

## 2. 移动和重构源码

- [x] 2.1 将 `agent.py` 移动到 `src/agent.py`，更新其 import 路径（使用 `from src.config import Settings`）
- [x] 2.2 从 `run.py` 提取 `Colors` 类到 `src/utils/colors.py`
- [x] 2.3 重写根目录 `run.py` 为薄入口（仅保留 import + asyncio.run()，更新 import 为 `from src.agent import root_agent`）

## 3. 清理冗余

- [x] 3.1 确认 `google_adk/` 虚拟环境包含所有必要依赖
- [x] 3.2 删除冗余的 `venv/` 虚拟环境目录（空壳，`google_adk/` 为工作环境）
- [x] 3.3 删除根目录旧的 `agent.py`（已移入 src/）

## 4. 验证和测试

- [x] 4.1 运行 `python run.py` 验证程序正常启动
- [ ] 4.2 测试 Agent 能正常加载 Skills 并响应请求
- [x] 4.3 确认所有 import 路径正确，无循环引用

## 5. 文档更新

- [x] 5.1 更新 `ADK_Skills_流程说明.md` 中的文件路径引用（agent.py → src/agent.py）
- [x] 5.2 在项目根目录创建 `PROJECT_STRUCTURE.md`，说明新的目录组织规范
