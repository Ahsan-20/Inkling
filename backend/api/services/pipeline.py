import sys
from pathlib import Path
from typing import Optional, Dict, Any

import requests

from api.config import (
    BIRD_DB_ROOT, USER_DATABASES_DIR, OLLAMA_CHAT_URL, DEFAULT_REQUEST_TIMEOUT_S,
)

_BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from schema_utils import get_schema_for_omnisql, get_schema_ddl    # noqa: E402
from sql_utils import extract_sql_omnisql, extract_sql_raw          # noqa: E402
from few_shot import FewShotRetriever                                # noqa: E402

from api.services import preprocess_service


class DatabaseNotFound(Exception):
    pass


def db_path_for(db_id: str) -> Path:
    bird = BIRD_DB_ROOT / db_id / f"{db_id}.sqlite"
    if bird.exists():
        return bird
    user = USER_DATABASES_DIR / f"{db_id}.sqlite"
    if user.exists():
        return user
    raise DatabaseNotFound(f"Database '{db_id}' not found")


def _is_user_db(db_path: Path) -> bool:
    try:
        return db_path.is_relative_to(USER_DATABASES_DIR)
    except AttributeError:
        try:
            db_path.relative_to(USER_DATABASES_DIR)
            return True
        except ValueError:
            return False


def _db_id_from_path(db_path: Path) -> str:
    return db_path.stem


_RICH_SCHEMA_STYLES = ("omnisql", "qwen3_base", "arctic_r1")
_CODE_BLOCK_STYLES = ("omnisql", "arctic_r1")

DEFAULT_FALLBACK_STYLE = "qwen3_base"
_KNOWN_MODEL_KEYWORDS = ("arctic", "omnisql", "qwen", "text2sql")


def safe_style_for(model_id: str, override: Optional[str] = None) -> str:
    from prompt_styles import _detect_style, AVAILABLE_STYLES  # local import to avoid cycle
    if override:
        return override if override in AVAILABLE_STYLES else DEFAULT_FALLBACK_STYLE
    name = (model_id or "").lower()
    if not any(kw in name for kw in _KNOWN_MODEL_KEYWORDS):
        return DEFAULT_FALLBACK_STYLE
    style = _detect_style(model_id)
    return style if style in AVAILABLE_STYLES else DEFAULT_FALLBACK_STYLE


def get_schema(db_path: Path, question: str, style: str,
               column_filter: Optional[Dict[str, set]] = None) -> str:
    if _is_user_db(db_path):
        db_id = _db_id_from_path(db_path)
        metadata = preprocess_service.load_metadata(db_id)
        if metadata is None:
            try:
                metadata = preprocess_service.preprocess_database(db_id, db_path)
            except preprocess_service.PreprocessError:
                metadata = None
        if metadata is not None:
            return preprocess_service.build_user_schema_prompt(db_path, metadata)
        return get_schema_ddl(str(db_path))

    if style in _RICH_SCHEMA_STYLES:
        return get_schema_for_omnisql(str(db_path), question, column_filter=column_filter)
    return get_schema_ddl(str(db_path))


def get_extractor(style: str):
    if style in _CODE_BLOCK_STYLES:
        return extract_sql_omnisql
    return extract_sql_raw


def call_ollama(model: str, system: Optional[str], user: str,
                temperature: float = 0.0, seed: Optional[int] = None,
                timeout: int = DEFAULT_REQUEST_TIMEOUT_S) -> str:
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": user})

    options: Dict[str, Any] = {"temperature": temperature, "num_predict": 2048}
    if seed is not None:
        options["seed"] = seed

    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "options": options,
    }
    resp = requests.post(OLLAMA_CHAT_URL, json=payload, timeout=timeout)
    resp.raise_for_status()
    return resp.json()["message"]["content"]


_FEW_SHOT_RETRIEVER: Optional[FewShotRetriever] = None


def get_few_shot_retriever() -> FewShotRetriever:
    global _FEW_SHOT_RETRIEVER
    if _FEW_SHOT_RETRIEVER is None:
        _FEW_SHOT_RETRIEVER = FewShotRetriever()
    return _FEW_SHOT_RETRIEVER
