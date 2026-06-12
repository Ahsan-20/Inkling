"""
Incremental tests for few-shot module.
  1. Download BIRD train data (fast, ~6 MB)
  2. Test single embedding via Ollama
  3. Test retrieval logic with a tiny synthetic subset
"""
import numpy as np
from few_shot import ensure_train_data, embed_text, TRAIN_JSON


def test_download():
    ensure_train_data()
    assert TRAIN_JSON.exists(), "train data file not created"
    import json
    with open(TRAIN_JSON, encoding="utf-8") as f:
        data = json.load(f)
    print(f"PASS: downloaded {len(data)} BIRD train examples")
    print(f"  First example: {data[0]['question'][:80]}")
    print(f"  First SQL:     {data[0]['SQL'][:80]}")
    return data


def test_single_embedding():
    emb = embed_text("How many users are in the system?")
    assert emb.shape[0] in (768, 384, 1024), f"unexpected dim: {emb.shape}"
    assert np.linalg.norm(emb) > 0, "zero embedding"
    print(f"PASS: embedded a question, dim={emb.shape[0]}, norm={np.linalg.norm(emb):.3f}")


def test_retrieval_on_tiny_subset(data):
    """Skip the full 6600 embedding — test retrieval logic on first 20 examples."""
    subset = data[:20]
    print(f"\nEmbedding 20 examples (quick sanity check, ~30s)...")
    embeddings = np.stack([embed_text(ex["question"]) for ex in subset])
    norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    norm_embs = embeddings / norms

    # Use one of the examples as the query — it should retrieve itself first
    query_idx = 5
    query_q = subset[query_idx]["question"]
    q_emb = embed_text(query_q)
    q_norm = q_emb / (np.linalg.norm(q_emb) or 1.0)
    sims = norm_embs @ q_norm

    top_idx = np.argsort(-sims)[:3]
    print(f"Query: {query_q[:80]}")
    print(f"Top 3 retrieved (top should be self):")
    for i, idx in enumerate(top_idx):
        print(f"  {i+1}. (sim={sims[idx]:.3f}) {subset[idx]['question'][:80]}")
    assert top_idx[0] == query_idx, f"self-retrieval failed: expected {query_idx}, got {top_idx[0]}"
    print("PASS: self-retrieval works (sanity check)")


if __name__ == "__main__":
    data = test_download()
    print()
    test_single_embedding()
    test_retrieval_on_tiny_subset(data)
    print("\nAll quick tests passed. Ready for full embedding run.")
