import json
import sqlite3
import uuid
from datetime import datetime, timezone

from app.config import AUDIT_DB


def init_audit_db():
    conn = sqlite3.connect(AUDIT_DB)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS audit_logs (
            id TEXT PRIMARY KEY,
            ts TEXT NOT NULL,
            thread_id TEXT NOT NULL,
            user_id TEXT,
            event_type TEXT NOT NULL,
            tool_name TEXT,
            payload TEXT
        )
    """)
    # 兼容旧表：如果之前没有 user_id 列，补上
    try:
        conn.execute("ALTER TABLE audit_logs ADD COLUMN user_id TEXT")
    except sqlite3.OperationalError:
        pass
    conn.commit()
    conn.close()


def write_audit(thread_id: str, event_type: str, payload: dict, user_id: str = ""):
    """写一条结构化审计事件。

    - 兼容旧调用：write_audit(thread_id, event_type, payload)
    - 新调用可传 user_id，或把 user_id 放进 payload
    """
    if not user_id and isinstance(payload, dict):
        user_id = payload.get("user_id", "") or ""

    conn = sqlite3.connect(AUDIT_DB)
    conn.execute(
        """
        INSERT INTO audit_logs
            (id, ts, thread_id, user_id, event_type, tool_name, payload)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            str(uuid.uuid4()),
            datetime.now(timezone.utc).isoformat(),
            thread_id,
            user_id,
            event_type,
            payload.get("tool") if isinstance(payload, dict) else None,
            json.dumps(payload, ensure_ascii=False),
        ),
    )
    conn.commit()
    conn.close()