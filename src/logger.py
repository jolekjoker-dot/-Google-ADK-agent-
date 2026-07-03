"""
对话持久化模块

将每次交互 turn 以 OpenAI messages 格式保存为 JSON 文件。
目录结构:
  conversations/
  ├── index.json
  └── sessions/<session_id>/
      ├── meta.json
      └── turn_NNN.json
"""

import json
from pathlib import Path
from datetime import datetime, timezone, timedelta


class TurnLogger:
    """对话日志管理器"""

    def __init__(self, root_dir: str | Path = "conversations"):
        self.root = Path(root_dir)
        self.index_path = self.root / "index.json"

    def _ensure_dirs(self, session_id: str) -> Path:
        """确保目录结构存在，返回会话目录路径"""
        session_dir = self.root / "sessions" / session_id
        session_dir.mkdir(parents=True, exist_ok=True)
        return session_dir

    # ── 内部辅助 ──────────────────────────────────

    def _load_index(self) -> dict:
        """读取 index.json，不存在则返回空字典"""
        if self.index_path.exists():
            with open(self.index_path, "r", encoding="utf-8") as f:
                return json.load(f)
        return {}

    def _save_index(self, index: dict) -> None:
        """写入 index.json（自动创建 conversations/ 目录）"""
        self.root.mkdir(parents=True, exist_ok=True)
        with open(self.index_path, "w", encoding="utf-8") as f:
            json.dump(index, f, ensure_ascii=False, indent=2)

    # ── 公开 API ──────────────────────────────────

    def new_session(self, model: str = "") -> str:
        """创建新会话，返回 session_id"""
        # ① 生成 ID: 日期 + 序号
        today = datetime.now().strftime("%Y-%m-%d")
        index = self._load_index()
        same_day = [sid for sid in index if sid.startswith(today)]
        session_id = f"{today}-{len(same_day) + 1:03d}"

        # ② 创建目录 + meta.json
        self._ensure_dirs(session_id)
        now = datetime.now(timezone(timedelta(hours=8))).isoformat()
        meta = {"session_id": session_id, "created": now, "model": model}
        with open(self.root / "sessions" / session_id / "meta.json",
                  "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)

        # ③ 写入 index.json
        index[session_id] = {
            "created": now,
            "last_active": now,
            "turn_count": 0,
            "model": model,
        }
        self._save_index(index)

        print(f"[logger] 新会话: {session_id}")
        return session_id

    def save_turn(self, session_id: str, turn_id: int,
                  messages: list[dict]) -> None:
        """保存一轮对话到 turn 文件，并更新 index"""
        # ① 组装 turn 数据
        now = datetime.now(timezone(timedelta(hours=8))).isoformat()
        turn_data = {
            "turn_id": turn_id,
            "timestamp": now,
            "messages": messages,
        }

        # ② 写入 turn 文件：turn_001.json, turn_002.json ...
        session_dir = self._ensure_dirs(session_id)
        filename = f"turn_{turn_id:03d}.json"
        with open(session_dir / filename, "w", encoding="utf-8") as f:
            json.dump(turn_data, f, ensure_ascii=False, indent=2)

        # ③ 更新 index
        index = self._load_index()
        if session_id in index:
            index[session_id]["last_active"] = now
            index[session_id]["turn_count"] = turn_id
        self._save_index(index)

    def list_sessions(self) -> list[dict]:
        """列出所有历史会话，按创建时间倒序"""
        index = self._load_index()
        result = []
        for sid, info in index.items():
            result.append({
                "session_id": sid,
                "created": info.get("created", ""),
                "last_active": info.get("last_active", ""),
                "turn_count": info.get("turn_count", 0),
                "model": info.get("model", ""),
            })
        # 最近创建的排最前
        result.sort(key=lambda x: x["created"], reverse=True)
        return result
