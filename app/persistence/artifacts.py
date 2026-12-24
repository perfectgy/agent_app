import json
import sqlite3
import uuid
from datetime import datetime, timezone

from app.config import ARTIFACT_DB


def init_artifact_db():
    conn = sqlite3.connect(ARTIFACT_DB)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS tool_artifacts (
            artifact_id TEXT PRIMARY KEY,
            ts TEXT NOT NULL,
            thread_id TEXT NOT NULL,
            tool_name TEXT,
            payload TEXT NOT NULL,
            summary TEXT
        )
    """)
    conn.commit()
    conn.close()


def save_artifact(thread_id: str, tool_name: str, payload: dict, summary: str) -> str:
    artifact_id = str(uuid.uuid4())
    conn = sqlite3.connect(ARTIFACT_DB)
    conn.execute(
        """
        INSERT INTO tool_artifacts
            (artifact_id, ts, thread_id, tool_name, payload, summary)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            artifact_id,
            datetime.now(timezone.utc).isoformat(),
            thread_id,
            tool_name,
            json.dumps(payload, ensure_ascii=False),
            summary,
        ),
    )
    conn.commit()
    conn.close()
    return artifact_id


def get_artifact(artifact_id: str) -> dict | None:
    conn = sqlite3.connect(ARTIFACT_DB)
    row = conn.execute(
        "SELECT tool_name, payload, summary FROM tool_artifacts WHERE artifact_id = ?",
        (artifact_id,),
    ).fetchone()
    conn.close()
    if not row:
        return None
    return {
        "tool_name": row[0],
        "payload": json.loads(row[1]),
        "summary": row[2],
    }