## ADDED Requirements

### Requirement: Turn 数据自动保存
系统 SHALL 在每次用户-模型交互完成后，自动将本轮对话保存为 JSON 文件。

#### Scenario: 一次完整对话后自动保存
- **WHEN** 用户输入一条消息并收到模型的最终文本回复
- **THEN** 系统 MUST 在 `conversations/sessions/<session_id>/` 下新建一个 `turn_NNN.json` 文件
- **AND** 文件内容 MUST 为合法的 JSON，包含 `turn_id`、`timestamp`、`messages` 数组

### Requirement: OpenAI messages 格式
turn 文件 SHALL 采用 OpenAI Chat Completions 的 messages 数组格式。

#### Scenario: 纯文本对话
- **WHEN** 一轮对话中无工具调用
- **THEN** messages MUST 包含一条 `{"role": "user", "content": "..."}` 和一条 `{"role": "assistant", "content": "..."}`

#### Scenario: 含工具调用的对话
- **WHEN** 一轮对话中包含 function_call 和 function_response
- **THEN** messages MUST 包含 `{"role": "assistant", "content": null, "tool_calls": [...]}` 和对应的 `{"role": "tool", "tool_call_id": "...", "content": "..."}` 条目

### Requirement: 会话索引
系统 SHALL 维护一个 `conversations/index.json` 文件，记录所有会话的元信息。

#### Scenario: 第一个会话创建
- **WHEN** 程序启动且 `conversations/` 目录为空
- **THEN** 系统 MUST 创建 `index.json`，新增当前会话条目（包含 session_id、创建时间、最后活跃时间、turn 计数、模型名）

#### Scenario: 已有会话时追加
- **WHEN** 后续 turn 产生或新会话创建
- **THEN** 系统 MUST 更新 `index.json` 中对应会话的 `last_active`、`turn_count` 字段

### Requirement: 目录自动创建
系统 SHALL 在首次写入时自动创建所需的目录结构。

#### Scenario: conversations 目录不存在
- **WHEN** 程序首次运行且根目录不存在 `conversations/` 目录
- **THEN** 系统 MUST 自动创建 `conversations/sessions/` 及所有必要的父目录

### Requirement: 零外部依赖
持久化模块 SHALL 仅使用 Python 标准库（json、pathlib、datetime），不引入新的第三方包。

#### Scenario: 依赖检查
- **WHEN** 导入 `src/logger.py`
- **THEN** 该模块 MUST 不依赖任何不在 `requirements.txt` 中的第三方包
