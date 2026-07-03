## 1. 新建 Logger 模块

- [x] 1.1 创建 `src/logger.py`，实现 `TurnLogger` 类
- [x] 1.2 实现 `_ensure_dirs()` — 自动创建目录结构
- [x] 1.3 实现 `new_session()` — 生成 session_id + 回写 index.json
- [x] 1.4 实现 `save_turn()` — 收集 messages 数组 → 写 turn_NNN.json → 更新 index.json
- [x] 1.5 实现 `list_sessions()` — 返回所有历史会话摘要（只做接口，不接入 CLI）

## 2. 接入 run.py

- [x] 2.1 在 `run.py` 中初始化 `TurnLogger` 实例和 session
- [x] 2.2 在 `run.py` 的 event 循环中收集 `messages` 数组（user → 所有 tool_call/tool → assistant text）
- [x] 2.3 在每个 turn 循环结束后调用 `logger.save_turn()`，turn_id 自增

## 3. 验证

- [x] 3.1 运行程序，完成一轮对话，确认 `conversations/sessions/<id>/turn_001.json` 文件生成
- [x] 3.2 确认 `conversations/index.json` 正确更新
- [x] 3.3 确认 JSON 格式符合 OpenAI messages 规范（有 tool_call 的轮次也要正确）
- [x] 3.4 运行第二轮对话，确认 `turn_002.json` 生成且 index 更新
