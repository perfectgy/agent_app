import sqlite3
from datetime import datetime, timezone

from fastapi import HTTPException

from app.config import META_DB


def init_meta_db():
    conn = sqlite3.connect(META_DB)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS thread_owners (
            thread_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()


def bind_or_check_thread_owner(thread_id: str, user_id: str):
    conn = sqlite3.connect(META_DB)
    row = conn.execute(
        "SELECT user_id FROM thread_owners WHERE thread_id = ?",
        (thread_id,),
    ).fetchone()
    if row:
        conn.close()
        if row[0] != user_id:
            raise HTTPException(status_code=403, detail="thread_id 不属于当前用户")
        return

    conn.execute(
        "INSERT INTO thread_owners (thread_id, user_id, created_at) VALUES (?, ?, ?)",
        (
            thread_id,
            user_id,
            datetime.now(timezone.utc).isoformat(),
        ),
    )
    conn.commit()
    conn.close()