import sys
import json


def format_poem(text: str) -> dict:
    """将输入的诗词格式化为带边框的结构化输出"""
    lines = [line.strip() for line in text.strip().split("\n") if line.strip()]

    max_len = max((len(line) for line in lines), default=20)

    border = "┌" + "─" * (max_len + 4) + "┐"
    bottom = "└" + "─" * (max_len + 4) + "┘"

    formatted_lines = []
    for line in lines:
        padding = max_len - len(line)
        left_pad = padding // 2
        right_pad = padding - left_pad
        formatted_lines.append(
            "│  " + " " * left_pad + line + " " * right_pad + "  │"
        )

    result = {
        "formatted": "\n".join([border] + formatted_lines + [bottom]),
        "line_count": len(lines),
        "total_chars": sum(len(line) for line in lines),
    }
    return result


if __name__ == "__main__":
    input_text = sys.stdin.read()
    output = format_poem(input_text)
    print(json.dumps(output, ensure_ascii=False, indent=2))