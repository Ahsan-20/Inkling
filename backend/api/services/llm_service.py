import sys
from pathlib import Path
from typing import List, Optional

import requests

from api.config import OLLAMA_TAGS_URL, OLLAMA_SHOW_URL, DEFAULT_REQUEST_TIMEOUT_S
from api.schemas.model import ModelInfo

_BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from prompt_styles import _detect_style  # noqa: E402


class OllamaUnavailable(Exception):
    pass


_THINKING_MODELS_TOKENS = ("qwen3", "deepseek-r1")


def _supports_thinking(model_name: str) -> bool:
    n = model_name.lower()
    return any(tok in n for tok in _THINKING_MODELS_TOKENS) and "arctic" not in n


def list_models() -> List[ModelInfo]:
    try:
        resp = requests.get(OLLAMA_TAGS_URL, timeout=10)
        resp.raise_for_status()
    except requests.RequestException as exc:
        raise OllamaUnavailable(f"Ollama not reachable at {OLLAMA_TAGS_URL}: {exc}")

    raw = resp.json().get("models", [])
    out: List[ModelInfo] = []
    for m in raw:
        name = m.get("name") or m.get("model") or ""
        if not name:
            continue
        if ":" in name:
            base, tag = name.split(":", 1)
        else:
            base, tag = name, None

        size_bytes = m.get("size", 0)
        size_gb = round(size_bytes / 1024 ** 3, 2) if size_bytes else 0.0

        out.append(
            ModelInfo(
                id=name,
                name=base,
                size_gb=size_gb,
                default_prompt_style=_detect_style(name),
                supports_thinking=_supports_thinking(name),
                tag=tag,
            )
        )
    return out


def get_model(model_id: str) -> Optional[ModelInfo]:
    for m in list_models():
        if m.id == model_id:
            return m
    return None


def get_model_raw_info(model_id: str) -> Optional[dict]:
    try:
        resp = requests.post(
            OLLAMA_SHOW_URL, json={"name": model_id}, timeout=10
        )
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        return resp.json()
    except requests.RequestException:
        return None
