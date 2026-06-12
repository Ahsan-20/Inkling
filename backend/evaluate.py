"""
OmniSQL evaluation pipeline against BIRD dev benchmark.

Reproduces the paper's setup:
  - Schema format (process_dataset.py / obtain_db_details)
  - Prompt template (process_dataset.py line 164-189)
  - SQL extraction (infer.py / parse_response — last ```sql``` block)
  - Execution comparison (evaluate_bird.py / compare_sql — frozenset equality)
  - Major voting (evaluate_bird.py / major_voting — group by execution result)

Usage:
    # Greedy (1 sample, temperature=0) — fast baseline
    python evaluate.py --model hf.co/mradermacher/OmniSQL-7B-GGUF:Q4_K_M --db california_schools

    # Paper-faithful: major voting (N=8, temperature=1.0) — slow but matches paper
    python evaluate.py --model hf.co/mradermacher/OmniSQL-7B-GGUF:Q4_K_M --db california_schools --n-samples 8 --temperature 1.0

    # Your finetuned Qwen3 4B
    python evaluate.py --model "hf.co/lINoRIl/qwen3-4B-text2sql-gguf-q4km:latest" --db california_schools
"""
import json
import argparse
import time
import re
import requests
from pathlib import Path
from tqdm import tqdm

from schema_utils import get_schema_ddl, get_schema_for_omnisql
from prompt_styles import get_prompt_for_model, AVAILABLE_STYLES, _detect_style
from sql_utils import (
    extract_sql_omnisql, extract_sql_raw,
    execute_sql, results_match, major_vote,
)
from self_correction import generate_with_self_correction
from few_shot import FewShotRetriever, format_examples_block
from schema_linking import link_schema
from sql_repair import repair_sql

# BIRD dev set — use dev_20240627 (the version OmniSQL was trained/evaluated on,
# per their process_dataset.sh line 10)
BIRD_DEV_JSON = Path(r"E:\fiverr\uni project\dev\dev_20240627\dev.json")
DB_ROOT       = Path(r"E:\fiverr\uni project\Alpha-SQL\data\bird\dev\dev_databases")
OLLAMA_URL    = "http://localhost:11434/api/chat"
RESULTS_DIR   = Path("results")


def call_ollama(model: str, system: str, user: str,
                temperature: float = 0.0, seed: int = None,
                timeout: int = 300) -> str:
    """Single call to Ollama's /api/chat."""
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": user})

    options = {"temperature": temperature, "num_predict": 2048}
    if seed is not None:
        options["seed"] = seed

    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "options": options,
    }
    resp = requests.post(OLLAMA_URL, json=payload, timeout=timeout)
    resp.raise_for_status()
    return resp.json()["message"]["content"]


def get_extractor(style: str):
    """Returns the right SQL extractor for the given prompt style."""
    if style == "omnisql":
        return extract_sql_omnisql  # exact parse_response replica
    return extract_sql_raw          # for our finetuned Qwen3 models


def get_schema(db_path: str, question: str, style: str,
               column_filter: dict = None) -> str:
    """
    Schema format depends on the model:
    - omnisql / qwen3_base: rich format (descriptions + examples + PK/FK)
    - qwen3_exact and other finetune styles: stripped format (matches training)
    column_filter (optional) narrows to specific tables/columns; only supported
    for omnisql/qwen3_base styles right now.
    """
    if style in ("omnisql", "qwen3_base", "arctic_r1"):
        return get_schema_for_omnisql(db_path, question, column_filter=column_filter)
    return get_schema_ddl(db_path)


def run_evaluation(model: str, db_filter: str = None, limit: int = None,
                   style_override: str = None, n_samples: int = 1,
                   temperature: float = 0.0, self_correct: bool = False,
                   few_shot_k: int = 0, schema_link_model: str = None,
                   sql_repair_enabled: bool = False,
                   difficulty_filter: str = None):
    with open(BIRD_DEV_JSON) as f:
        dev_data = json.load(f)

    if db_filter:
        dev_data = [q for q in dev_data if q["db_id"] == db_filter]
    if difficulty_filter:
        wanted = {d.strip().lower() for d in difficulty_filter.split(",")}
        dev_data = [q for q in dev_data if q.get("difficulty", "").lower() in wanted]
    if limit:
        dev_data = dev_data[:limit]

    RESULTS_DIR.mkdir(exist_ok=True)

    style = style_override or _detect_style(model)
    extractor = get_extractor(style)

    model_tag = re.sub(r"[^a-zA-Z0-9_]", "_", model)
    sc_tag   = "_sc" if self_correct else ""
    fs_tag   = f"_fs{few_shot_k}" if few_shot_k > 0 else ""
    sl_tag   = "_sl" if schema_link_model else ""
    rep_tag  = "_rep" if sql_repair_enabled else ""
    diff_tag = f"_d{difficulty_filter.replace(',', '-')}" if difficulty_filter else ""
    mode_tag = f"n{n_samples}_t{temperature}{sc_tag}{fs_tag}{sl_tag}{rep_tag}{diff_tag}"
    out_path = RESULTS_DIR / f"{model_tag}__{style}__{mode_tag}.json"

    # Load few-shot retriever once if enabled (slow on first run — embeds 6.6K train Qs)
    retriever = None
    if few_shot_k > 0:
        print(f"[few-shot] Loading retriever (k={few_shot_k})...")
        retriever = FewShotRetriever()

    results = []
    correct = 0
    errors  = 0

    print(f"\nModel        : {model}")
    print(f"Style        : {style}")
    print(f"N samples    : {n_samples}")
    print(f"Temperature  : {temperature}")
    print(f"Aggregation  : {'major_voting' if n_samples > 1 else 'greedy'}")
    print(f"Self-correct : {self_correct}")
    print(f"Few-shot k   : {few_shot_k}")
    print(f"Schema linker: {schema_link_model or 'disabled'}")
    print(f"SQL repair   : {sql_repair_enabled}")
    print(f"Difficulty   : {difficulty_filter or 'all'}")
    print(f"Questions    : {len(dev_data)}")
    print(f"DB filter    : {db_filter or 'all'}\n")

    repair_applied = 0
    repair_helped  = 0

    linker_used      = 0
    linker_fallbacks = 0

    retries_triggered = 0
    retries_fixed     = 0

    for item in tqdm(dev_data):
        qid        = item["question_id"]
        question   = item["question"]
        evidence   = item.get("evidence", "")
        db_id      = item["db_id"]
        gold_sql   = item["SQL"]
        difficulty = item.get("difficulty", "unknown")
        db_path    = str(DB_ROOT / db_id / f"{db_id}.sqlite")

        # Optional schema linking — use a small model to filter columns
        column_filter = None
        if schema_link_model and style in ("omnisql", "qwen3_base", "arctic_r1"):
            full_schema = get_schema(db_path, question, style)
            column_filter = link_schema(
                schema_link_model, db_path, full_schema, question, evidence
            )
            if column_filter:
                linker_used += 1
            else:
                linker_fallbacks += 1

        schema_ddl = get_schema(db_path, question, style, column_filter=column_filter)
        prompt     = get_prompt_for_model(model, schema_ddl, question, evidence,
                                          style_override=style_override)

        # Inject few-shot examples by prepending to the user prompt
        if retriever is not None:
            shots = retriever.retrieve(question, k=few_shot_k, exclude_db=db_id)
            if shots:
                prompt["user"] = format_examples_block(shots) + prompt["user"]

        # Generate N samples
        responses = []
        sample_sqls = []
        t0 = time.time()
        error_msg = ""

        for sample_idx in range(n_samples):
            try:
                seed = sample_idx if n_samples > 1 else None

                if self_correct:
                    # Wrap the call+extract in a self-correction loop
                    def _gen(system, user, _sd=seed, _t=temperature):
                        return call_ollama(model, system, user,
                                           temperature=_t, seed=_sd)

                    result = generate_with_self_correction(
                        _gen, extractor, db_path,
                        prompt["system"], prompt["user"],
                        max_retries=1,
                    )
                    responses.append(result)  # store full attempts log
                    sample_sqls.append(result["sql"])
                    if result["retried"]:
                        retries_triggered += 1
                        if len(result["attempts"]) >= 2 and not result["attempts"][-1]["error"]:
                            retries_fixed += 1
                else:
                    resp = call_ollama(model, prompt["system"], prompt["user"],
                                       temperature=temperature, seed=seed)
                    responses.append(resp)
                    sample_sqls.append(extractor(resp))
            except Exception as e:
                error_msg = str(e)
                errors += 1
                responses.append("")
                sample_sqls.append("")

        elapsed = round(time.time() - t0, 2)

        # Pick final SQL: greedy (first) or major vote
        if n_samples > 1:
            pred_sql = major_vote(db_path, sample_sqls)
        else:
            pred_sql = sample_sqls[0] if sample_sqls else ""

        # Post-processing SQL repair (zero extra LLM calls)
        if sql_repair_enabled and pred_sql:
            original_sql = pred_sql
            pred_sql = repair_sql(pred_sql, db_path)
            if pred_sql != original_sql:
                repair_applied += 1

        # Execution accuracy
        gold_result = execute_sql(db_path, gold_sql)
        pred_result = execute_sql(db_path, pred_sql) if pred_sql else None
        is_correct  = results_match(pred_result, gold_result)
        if is_correct:
            correct += 1

        results.append({
            "question_id":  qid,
            "db_id":        db_id,
            "difficulty":   difficulty,
            "question":     question[:80],
            "gold_sql":     gold_sql,
            "pred_sql":     pred_sql,
            "n_samples":    n_samples,
            "sample_sqls":  sample_sqls if n_samples > 1 else None,
            "correct":      is_correct,
            "elapsed_s":    elapsed,
            "error":        error_msg,
        })

    total    = len(dev_data)
    accuracy = round(correct / total * 100, 2) if total else 0

    breakdown = {}
    for r in results:
        d = r["difficulty"]
        if d not in breakdown:
            breakdown[d] = {"correct": 0, "total": 0}
        breakdown[d]["total"] += 1
        if r["correct"]:
            breakdown[d]["correct"] += 1

    summary = {
        "model":         model,
        "style":         style,
        "n_samples":     n_samples,
        "temperature":   temperature,
        "aggregation":   "major_voting" if n_samples > 1 else "greedy",
        "self_correct":  self_correct,
        "retries_triggered": retries_triggered,
        "retries_fixed":     retries_fixed,
        "few_shot_k":    few_shot_k,
        "schema_link_model": schema_link_model,
        "linker_used":       linker_used,
        "linker_fallbacks":  linker_fallbacks,
        "sql_repair_enabled": sql_repair_enabled,
        "repair_applied":     repair_applied,
        "difficulty_filter":  difficulty_filter,
        "db_filter":     db_filter,
        "total":         total,
        "correct":       correct,
        "accuracy":      accuracy,
        "errors":        errors,
        "avg_time_s":    round(sum(r["elapsed_s"] for r in results) / total, 2) if total else 0,
        "difficulty_breakdown": {
            k: {"correct": v["correct"], "total": v["total"],
                "pct": round(v["correct"] / v["total"] * 100, 1) if v["total"] else 0}
            for k, v in breakdown.items()
        },
        "results": results,
    }

    with open(out_path, "w") as f:
        json.dump(summary, f, indent=2)

    print(f"\n{'='*52}")
    print(f"ACCURACY  : {accuracy}%  ({correct}/{total})")
    print(f"AVG TIME  : {summary['avg_time_s']}s/query  (x{n_samples} samples)")
    print(f"ERRORS    : {errors}")
    if self_correct:
        print(f"RETRIES   : {retries_triggered} triggered, {retries_fixed} fixed")
    if schema_link_model:
        print(f"LINKING   : {linker_used} used filtered schema, {linker_fallbacks} fell back to full")
    if sql_repair_enabled:
        print(f"REPAIR    : applied to {repair_applied}/{total} queries")
    print(f"\nDifficulty breakdown:")
    for diff, vals in sorted(summary["difficulty_breakdown"].items()):
        print(f"  {diff:12s}: {vals['pct']:5.1f}%  ({vals['correct']}/{vals['total']})")
    print(f"\nSaved: {out_path}")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--model",       default="hf.co/mradermacher/OmniSQL-7B-GGUF:Q4_K_M")
    parser.add_argument("--db",          default=None, help="Filter to one DB id")
    parser.add_argument("--limit",       type=int, default=None)
    parser.add_argument("--style",       default=None, choices=AVAILABLE_STYLES,
                        help="Override auto-detected prompt style")
    parser.add_argument("--n-samples",   type=int, default=1,
                        help="N samples for major voting (paper uses 8). Default: 1 (greedy)")
    parser.add_argument("--temperature", type=float, default=None,
                        help="Sampling temperature. Defaults: 0 if n=1, 1.0 if n>1")
    parser.add_argument("--self-correct", action="store_true",
                        help="Enable execution-feedback retry (1 retry on SQL error)")
    parser.add_argument("--few-shot", type=int, default=0, dest="few_shot_k",
                        help="Inject top-K similar (question, SQL) examples from BIRD train. 0=disabled")
    parser.add_argument("--schema-link", type=str, default=None, dest="schema_link_model",
                        help="Ollama model name to use as schema linker (e.g. 'qwen3:8b'). Empty disables.")
    parser.add_argument("--sql-repair", action="store_true", dest="sql_repair_enabled",
                        help="Apply post-generation SQL repair (fix wrong-table column refs, missing backticks)")
    parser.add_argument("--difficulty", type=str, default=None, dest="difficulty_filter",
                        help="Comma-separated difficulty filter (e.g. 'moderate,challenging')")
    args = parser.parse_args()

    # Default temperature based on n_samples (matches paper convention)
    if args.temperature is None:
        args.temperature = 1.0 if args.n_samples > 1 else 0.0

    run_evaluation(args.model, db_filter=args.db, limit=args.limit,
                   style_override=args.style, n_samples=args.n_samples,
                   temperature=args.temperature, self_correct=args.self_correct,
                   few_shot_k=args.few_shot_k,
                   schema_link_model=args.schema_link_model,
                   sql_repair_enabled=args.sql_repair_enabled,
                   difficulty_filter=args.difficulty_filter)
