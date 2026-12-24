import os
from pathlib import Path
from dotenv import load_dotenv

# 项目根目录：app/config.py 的上一级上一级
ROOT_DIR = Path(__file__).resolve().parent.parent

# 显式加载项目根下的 .env，不依赖 cwd
load_dotenv(ROOT_DIR / ".env")

ZHIPU_API_KEY = os.getenv("ZHIPU_API_KEY")
if not ZHIPU_API_KEY:
    raise RuntimeError("ZHIPU_API_KEY 未配置，请检查 .env")

MODEL_NAME = os.getenv("MODEL_NAME", "glm-5.3-flash")
ZHIPU_BASE_URL = os.getenv("ZHIPU_BASE_URL", "https://open.bigmodel.cn/api/paas/v4/")

DATA_DIR = ROOT_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

AUDIT_DB = str(DATA_DIR / "audit.db")
ARTIFACT_DB = str(DATA_DIR / "artifacts.db")
META_DB = str(DATA_DIR / "thread_meta.db")
LTM_DB = str(DATA_DIR / "long_term_memory.db")
CHECKPOINT_DB = str(DATA_DIR / "agent_memory.db")

EXTERNALIZE_CHARS = int(os.getenv("EXTERNALIZE_CHARS", "500"))
RECENT_CHARS_BUDGET = int(os.getenv("RECENT_CHARS_BUDGET", "6000"))
MIN_SUMMARIZE_CHARS = int(os.getenv("MIN_SUMMARIZE_CHARS", "1200"))
MIN_SUMMARIZE_MESSAGES = int(os.getenv("MIN_SUMMARIZE_MESSAGES", "6"))

MAX_REVIEW_ROUNDS = 3