import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent

try:
    from dotenv import load_dotenv
    load_dotenv(BACKEND_DIR / ".env")
except ImportError:
    pass

RESULTS_DIR        = BACKEND_DIR / "results"

STORAGE_DIR        = BACKEND_DIR / "api" / "storage"
USER_DATABASES_DIR = STORAGE_DIR / "user_databases"
PREPROCESSED_DIR   = STORAGE_DIR / "preprocessed"
METADATA_DB_PATH   = STORAGE_DIR / "metadata.db"

BIRD_DEV_JSON = Path(os.environ.get(
    "INKLING_BIRD_DEV_JSON",
    str(BACKEND_DIR / "data" / "bird" / "dev" / "dev.json"),
))
BIRD_DB_ROOT = Path(os.environ.get(
    "INKLING_BIRD_DB_ROOT",
    str(BACKEND_DIR / "data" / "bird" / "dev" / "dev_databases"),
))

OLLAMA_BASE_URL = os.environ.get("INKLING_OLLAMA_URL", "http://localhost:11434")
OLLAMA_TAGS_URL = f"{OLLAMA_BASE_URL}/api/tags"
OLLAMA_CHAT_URL = f"{OLLAMA_BASE_URL}/api/chat"
OLLAMA_SHOW_URL = f"{OLLAMA_BASE_URL}/api/show"

DEFAULT_REQUEST_TIMEOUT_S = int(os.environ.get("INKLING_REQUEST_TIMEOUT_S", "300"))
DEFAULT_QUERY_TIMEOUT_S   = int(os.environ.get("INKLING_QUERY_TIMEOUT_S",   "30"))
MAX_RESULT_ROWS           = int(os.environ.get("INKLING_MAX_RESULT_ROWS",   "1000"))
MAX_UPLOAD_SIZE_MB        = int(os.environ.get("INKLING_MAX_UPLOAD_MB",     "200"))

CORS_ORIGINS = [
    "http://localhost:5173",
    "http://localhost:3000",
    "http://127.0.0.1:5173",
    "http://127.0.0.1:3000",
]

STORAGE_DIR.mkdir(parents=True, exist_ok=True)
USER_DATABASES_DIR.mkdir(parents=True, exist_ok=True)
PREPROCESSED_DIR.mkdir(parents=True, exist_ok=True)
