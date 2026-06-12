"""
Few-shot retrieval module.

Strategy (DAIL-SQL-inspired, https://arxiv.org/abs/2308.15363):
  1. Embed all BIRD train question+SQL pairs with nomic-embed-text (one-time, cached)
  2. At inference: embed dev question, retrieve top-K nearest by cosine similarity
  3. Inject the top-K (question, SQL) pairs into the prompt as in-context examples

Data source: HuggingFace `birdsql/bird23-train-filtered` — the same dataset
the user finetuned their Qwen3 models on. ~6,600 high-quality BIRD train examples.

Embeddings are cached to `few_shot_cache/embeddings.npz` so we only compute them
once. Re-running is fast.
"""
import json
import os
import requests
import numpy as np
from pathlib import Path

CACHE_DIR  = Path("few_shot_cache")
TRAIN_JSON = CACHE_DIR / "bird_train.json"
EMB_CACHE  = CACHE_DIR / "embeddings.npz"
OLLAMA_EMB_URL = "http://localhost:11434/api/embeddings"
EMB_MODEL  = "nomic-embed-text:latest"

# HuggingFace dataset (JSONL) — same data the user finetuned on
HF_JSONL_URL = ("https://huggingface.co/datasets/birdsql/bird23-train-filtered/"
                "resolve/main/data/train-00000-of-00001.jsonl")


# ─── Data fetching ───────────────────────────────────────────────────────────

def ensure_train_data():
    """Download BIRD train JSONL if not cached locally. ~1 MB, fast."""
    CACHE_DIR.mkdir(exist_ok=True)
    if TRAIN_JSON.exists():
        return

    print(f"[few-shot] Downloading BIRD train data from HuggingFace...")
    resp = requests.get(HF_JSONL_URL, timeout=120, stream=True)
    resp.raise_for_status()

    raw_path = CACHE_DIR / "bird_train_raw.jsonl"
    with open(raw_path, "wb") as f:
        for chunk in resp.iter_content(chunk_size=8192):
            f.write(chunk)

    # Parse JSONL — one JSON object per line
    cleaned = []
    with open(raw_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            q = r.get("question") or ""
            sql = r.get("SQL") or r.get("sql") or r.get("query") or ""
            db_id = r.get("db_id") or ""
            evidence = r.get("evidence") or ""
            if q and sql:
                cleaned.append({
                    "question": str(q).strip(),
                    "SQL":      str(sql).strip(),
                    "db_id":    str(db_id).strip(),
                    "evidence": str(evidence).strip(),
                })

    with open(TRAIN_JSON, "w", encoding="utf-8") as f:
        json.dump(cleaned, f, ensure_ascii=False)
    raw_path.unlink()
    print(f"[few-shot] Cached {len(cleaned)} train examples to {TRAIN_JSON}")


# ─── Embedding ───────────────────────────────────────────────────────────────

def embed_text(text: str) -> np.ndarray:
    """Get a single embedding from Ollama's nomic-embed-text."""
    resp = requests.post(
        OLLAMA_EMB_URL,
        json={"model": EMB_MODEL, "prompt": text},
        timeout=30,
    )
    resp.raise_for_status()
    return np.array(resp.json()["embedding"], dtype=np.float32)


def ensure_embeddings(examples: list) -> np.ndarray:
    """Compute or load cached embeddings for all train questions."""
    if EMB_CACHE.exists():
        cached = np.load(EMB_CACHE)
        if cached["count"].item() == len(examples):
            return cached["embeddings"]

    print(f"[few-shot] Computing embeddings for {len(examples)} train questions "
          f"(one-time, ~10-20 min)...")
    embeddings = []
    for i, ex in enumerate(examples):
        if i > 0 and i % 200 == 0:
            print(f"[few-shot]   {i}/{len(examples)}...")
        try:
            emb = embed_text(ex["question"])
            embeddings.append(emb)
        except Exception as e:
            print(f"[few-shot]   skip {i}: {e}")
            embeddings.append(np.zeros(768, dtype=np.float32))

    arr = np.stack(embeddings)
    np.savez(EMB_CACHE, embeddings=arr, count=np.array(len(examples)))
    print(f"[few-shot] Cached embeddings to {EMB_CACHE}")
    return arr


# ─── Retrieval ───────────────────────────────────────────────────────────────

class FewShotRetriever:
    def __init__(self):
        ensure_train_data()
        with open(TRAIN_JSON, encoding="utf-8") as f:
            self.examples = json.load(f)
        self.embeddings = ensure_embeddings(self.examples)
        # Normalize for cosine similarity via dot product
        norms = np.linalg.norm(self.embeddings, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        self.norm_embs = self.embeddings / norms

    def retrieve(self, question: str, k: int = 3,
                 exclude_db: str = None) -> list:
        """Return top-k most similar (question, SQL) pairs to the input question."""
        try:
            q_emb = embed_text(question)
        except Exception:
            return []
        q_norm = q_emb / (np.linalg.norm(q_emb) or 1.0)
        sims = self.norm_embs @ q_norm

        if exclude_db:
            for i, ex in enumerate(self.examples):
                if ex["db_id"] == exclude_db:
                    sims[i] = -1.0

        top_idx = np.argsort(-sims)[:k]
        return [self.examples[i] for i in top_idx]


# ─── Prompt injection ────────────────────────────────────────────────────────

def format_examples_block(examples: list) -> str:
    """Format retrieved examples as a few-shot block to prepend to the user prompt."""
    if not examples:
        return ""
    lines = ["Here are similar examples for reference:\n"]
    for i, ex in enumerate(examples, 1):
        lines.append(f"Example {i}:")
        lines.append(f"Question: {ex['question']}")
        if ex.get("evidence"):
            lines.append(f"Hint: {ex['evidence']}")
        lines.append(f"SQL: {ex['SQL']}")
        lines.append("")
    lines.append("---")
    lines.append("Now answer the following:")
    lines.append("")
    return "\n".join(lines)
