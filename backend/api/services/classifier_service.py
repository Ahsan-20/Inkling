import re
import sqlite3
from pathlib import Path
from typing import Optional

import requests

from api.config import OLLAMA_CHAT_URL

GENERAL_MODEL = "qwen3:8b"
DEFAULT_CLASSIFIER_TIMEOUT = 30

_GENERAL_PATTERNS = [
    r"^\s*(hi|hello|hey|sup|yo|howdy|greetings)\b[!\.\?\s]*$",
    r"^\s*good (morning|afternoon|evening|night)\b[!\.\?\s]*$",
    r"^\s*(thanks|thank you|ty|thx|cheers|appreciate it)\b[!\.\?\s]*$",
    r"^\s*(bye|goodbye|see you|see ya|later|cya|peace)\b[!\.\?\s]*$",
    r"^\s*(who are you|what are you|what is this|what is inkling)\s*\??$",
    r"^\s*what can you do\s*\??$",
    r"^\s*how (are|do) you\b.*$",
    r"^\s*(help|info|about)\s*\??$",
    r"^\s*(ok|okay|cool|nice|got it)\s*[!\.\?]*\s*$",
]
_GENERAL_RE = [re.compile(p, re.IGNORECASE) for p in _GENERAL_PATTERNS]


def _heuristic_classify(question: str) -> Optional[str]:
    q = question.strip()
    if len(q) < 3:
        return "general"
    if any(p.match(q) for p in _GENERAL_RE):
        return "general"
    return None


def _quick_schema_summary(db_path: Path, max_tables: int = 12) -> str:
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        cur = conn.cursor()
        cur.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%' LIMIT ?",
            (max_tables,),
        )
        tables = [r[0] for r in cur.fetchall()]
        conn.close()
        return ", ".join(tables) if tables else "(no tables)"
    except Exception:
        return "(unknown schema)"


_CLASSIFIER_SYSTEM = (
    "You are a router. Decide whether a user message is asking about data in a database "
    "(answerable with SQL) or just general chat (greeting, smalltalk, or a question that "
    "is unrelated to the database). Respond with EXACTLY one word: either 'sql' or 'general'. "
    "No punctuation, no explanation."
)


def classify_question(
    question: str,
    db_path: Path,
    classifier_model: str = GENERAL_MODEL,
    timeout: int = DEFAULT_CLASSIFIER_TIMEOUT,
) -> str:
    heuristic = _heuristic_classify(question)
    if heuristic is not None:
        return heuristic

    schema_summary = _quick_schema_summary(db_path)
    user_msg = (
        f"Database tables: {schema_summary}\n\n"
        f"User message: {question}\n\n"
        f"Classification (sql or general):"
    )
    payload = {
        "model": classifier_model,
        "messages": [
            {"role": "system", "content": _CLASSIFIER_SYSTEM},
            {"role": "user",   "content": user_msg},
        ],
        "stream": False,
        "think": False,
        "options": {"temperature": 0.0, "num_predict": 8},
    }
    try:
        r = requests.post(OLLAMA_CHAT_URL, json=payload, timeout=timeout)
        r.raise_for_status()
        raw = r.json()["message"]["content"].strip().lower()
        if "general" in raw:
            return "general"
        return "sql"
    except Exception:
        return "sql"
