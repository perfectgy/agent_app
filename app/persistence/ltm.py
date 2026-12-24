import sqlite3
import threading
from datetime import datetime, timezone

from langgraph.store.sqlite import SqliteStore

from app.config import LTM_DB

ltm_lock = threading.RLock()
ltm_store = None
ltm_conn = None


def init_ltm():
    """在 FastAPI lifespan 中调用。"""
    global ltm_store, ltm_conn
    if ltm_conn is not None:
        return ltm_store

    ltm_conn = sqlite3.connect(
        LTM_DB,
        check_same_thread=False,
        isolation_level=None,
    )
    ltm_store = SqliteStore(ltm_conn)
    ltm_store.setup()
    return ltm_store


def close_ltm():
    global ltm_store, ltm_conn
    if ltm_conn is not None:
        try:
            ltm_conn.close()
        except Exception:
            pass
    ltm_conn = None
    ltm_store = None


def is_ltm_ready() -> bool:
    return ltm_store is not None


def ltm_put(user_id: str, key: str, value: str):
    if ltm_store is None:
        raise RuntimeError("长期记忆 Store 未初始化")

    record = {
        "value": value,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    try:
        with ltm_lock:
            ltm_store.put(("memories", user_id), key, record)
    except Exception:
        try:
            if ltm_conn is not None:
                ltm_conn.rollback()
        except Exception:
            pass
        raise


def ltm_search(user_id: str, limit: int = 50):
    if ltm_store is None:
        raise RuntimeError("长期记忆 Store 未初始化")

    try:
        with ltm_lock:
            return ltm_store.search(("memories", user_id), limit=limit)
    except Exception:
        try:
            if ltm_conn is not None:
                ltm_conn.rollback()
        except Exception:
            pass
        raise