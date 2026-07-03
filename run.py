"""
run.py — 交互式运行诗词/故事助手（薄入口）

展示 4 种消息类型并持久化到 conversations/ 目录：
① function_call        — 模型调用工具
② function_response    — 工具返回结果
③ text                 — 纯文本
④ executable_code / code_execution_result — 代码执行
"""
from dotenv import load_dotenv
load_dotenv()
import asyncio
import json

from src.agent import root_agent
from src.config import settings  # ← 新增，用于传 model 名
from src.utils.colors import Colors
from src.logger import TurnLogger  # ← 新增

from google.adk.runners import InMemoryRunner
from google.genai import types


def print_banner():
    print()
    print(f"{Colors.CYAN}{Colors.BOLD}{'='*60}{Colors.RESET}")
    print(f"{Colors.CYAN}{Colors.BOLD}  诗词故事助手 — Google ADK Skills 演示{Colors.RESET}")
    print(f"{Colors.CYAN}{Colors.BOLD}{'='*60}{Colors.RESET}")
    print()
    print(f"  {Colors.YELLOW}可用技能：{Colors.RESET}")
    print(f"    🎵 chinese-poet  — 中国古典诗词创作")
    print(f"    📖 story-teller  — 故事创作")
    print()
    print(f"  {Colors.DIM}试试说：{Colors.RESET}")
    print(f'    "帮我写一首关于月亮的七言绝句"')
    print(f'    "讲一个关于勇气的童话故事"')
    print()
    print(f"  {Colors.DIM}输入 quit 或 exit 退出{Colors.RESET}")
    print(f"{Colors.CYAN}{'='*60}{Colors.RESET}")
    print()


def _ignore_litellm_timeout(loop, context):
    """抑制 LiteLLM 后台日志线程的 TimeoutError"""
    msg = context.get("message", "")
    if "logging_worker" in str(msg):
        return  # 静默忽略
    loop.default_exception_handler(context)


async def main():
    # ── 抑制 LiteLLM 后台线程告警 ──────────────
    loop = asyncio.get_running_loop()
    loop.set_exception_handler(_ignore_litellm_timeout)

    # ── 初始化 ────────────────────────────────────
    runner = InMemoryRunner(
        agent=root_agent,
        app_name="poetry_story_app",
    )

    session = await runner.session_service.create_session(
        app_name="poetry_story_app",
        user_id="demo_user",
    )

    # ← 新增：初始化日志器
    logger = TurnLogger()
    session_id = logger.new_session(model=settings.MODEL_NAME)
    turn_counter = 0

    print_banner()

    while True:
        try:
            user_input = input(f"{Colors.GREEN}👤 你: {Colors.RESET}")
        except (EOFError, KeyboardInterrupt):
            print(f"\n{Colors.DIM}再见！{Colors.RESET}")
            break

        if user_input.lower() in ("quit", "exit", "q"):
            print(f"{Colors.DIM}再见！{Colors.RESET}")
            break

        if not user_input.strip():
            continue

        # ← 新增：每轮开始时初始化 messages，user 是第一条
        messages = [{"role": "user", "content": user_input}]
        tool_call_seq = 0  # 用于生成 call_001, call_002 ...

        content = types.Content(
            role="user",
            parts=[types.Part.from_text(text=user_input)],
        )

        print(f"\n{Colors.MAGENTA}🤖 助手: {Colors.RESET}", end="", flush=True)

        async for event in runner.run_async(
            user_id="demo_user",
            session_id=session.id,
            new_message=content,
        ):
            if event.content and event.content.parts:
                for part in event.content.parts:

                    # ── function_call → assistant 的 tool_calls 消息
                    if part.function_call:
                        func_name = part.function_call.name
                        args = part.function_call.args or {}
                        print(f"\n  {Colors.YELLOW}🔧 [function_call] → {func_name}({args}){Colors.RESET}")
                        print(f"{Colors.MAGENTA}🤖 助手: {Colors.RESET}", end="", flush=True)

                        tool_call_seq += 1
                        call_id = f"call_{tool_call_seq:03d}"
                        messages.append({
                            "role": "assistant",
                            "content": None,
                            "tool_calls": [{
                                "id": call_id,
                                "type": "function",
                                "function": {
                                    "name": func_name,
                                    "arguments": json.dumps(args, ensure_ascii=False),
                                }
                            }]
                        })

                    # ── function_response → tool 消息
                    if part.function_response:
                        resp_name = part.function_response.name
                        resp_str = str(part.function_response.response)
                        resp_preview = resp_str[:80] if len(resp_str) > 80 else resp_str
                        print(f"\n  {Colors.DIM}📨 [function_response] ← {resp_name}: {resp_preview}...{Colors.RESET}")
                        print(f"{Colors.MAGENTA}🤖 助手: {Colors.RESET}", end="", flush=True)

                        messages.append({
                            "role": "tool",
                            "tool_call_id": f"call_{tool_call_seq:03d}",
                            "content": resp_str,
                        })

                    # ── text → assistant 消息（连续 text 合并到同一条）
                    if part.text:
                        print(part.text, end="", flush=True)

                        last = messages[-1] if messages else None
                        if last and last["role"] == "assistant" and last.get("tool_calls") is None:
                            # 上一条也是纯文本 → 追加
                            last["content"] += part.text
                        else:
                            # 新开一条 assistant 消息
                            messages.append({"role": "assistant", "content": part.text})

                    # ── 代码执行（保留原有展示，也加入 messages）
                    if getattr(part, "executable_code", None):
                        print(f"\n  {Colors.CYAN}💻 [executable_code] ← 执行代码{Colors.RESET}")
                        print(f"{Colors.MAGENTA}🤖 助手: {Colors.RESET}", end="", flush=True)

                    if getattr(part, "code_execution_result", None):
                        result = part.code_execution_result
                        output_preview = str(result.output)[:80] if result.output else "(无输出)"
                        print(f"\n  {Colors.CYAN}📊 [code_execution_result] ← {output_preview}{Colors.RESET}")
                        print(f"{Colors.MAGENTA}🤖 助手: {Colors.RESET}", end="", flush=True)

        print("\n")

        # ← 新增：每轮结束后保存
        turn_counter += 1
        logger.save_turn(session_id, turn_counter, messages)


if __name__ == "__main__":
    asyncio.run(main())
