import asyncio
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from api.config import BIRD_DEV_JSON, RESULTS_DIR
from api.schemas.eval import EvalRunRequest
from api.storage import metadata
from api.services import pipeline

_BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from prompt_styles import (                              # noqa: E402
    get_prompt_for_model, _detect_style, AVAILABLE_STYLES,
)
from sql_utils import (                                  # noqa: E402
    execute_sql, results_match, major_vote,
)
from sql_repair import repair_sql                        # noqa: E402
from schema_linking import link_schema                   # noqa: E402
from self_correction import generate_with_self_correction  # noqa: E402
from few_shot import format_examples_block                 # noqa: E402


class _RunState:
    def __init__(self, run_id: str):
        self.run_id = run_id
        self.event_queue: asyncio.Queue = asyncio.Queue(maxsize=200)
        self.cancel_flag: bool = False
        self.task: Optional[asyncio.Task] = None
        self.start_time: float = time.time()


_RUNS: Dict[str, _RunState] = {}


class EvalError(Exception):
    pass


DatabaseNotFound = pipeline.DatabaseNotFound


class RunNotFound(EvalError):
    pass


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_filename_tag(model_id: str, style: str, flags: dict) -> str:
    model_tag = re.sub(r"[^a-zA-Z0-9_]", "_", model_id)
    n = flags.get("n_samples", 1)
    t = flags.get("temperature")
    if t is None:
        t = 1.0 if n > 1 else 0.0
    sc = "_sc" if flags.get("self_correct") else ""
    fs = f"_fs{flags['few_shot_k']}" if flags.get("few_shot_k", 0) > 0 else ""
    sl = "_sl" if flags.get("schema_link_model") else ""
    rep = "_rep" if flags.get("sql_repair") else ""
    return f"{model_tag}__{style}__n{n}_t{t}{sc}{fs}{sl}{rep}"


def list_runs(limit: int = 100):
    return metadata.list_eval_runs(limit=limit)


def get_run(run_id: str):
    return metadata.get_eval_run(run_id)


def get_run_with_results(run_id: str) -> Optional[Dict[str, Any]]:
    run = metadata.get_eval_run(run_id)
    if run is None:
        return None
    if run["status"] == "complete" and run.get("result_file_path"):
        try:
            with open(run["result_file_path"], encoding="utf-8") as f:
                result = json.load(f)
            run["difficulty_breakdown"] = result.get("difficulty_breakdown")
            run["avg_time_s"] = result.get("avg_time_s")
            run["errors"] = result.get("errors")
            run["per_question"] = result.get("results")
        except Exception:
            pass
    return run


def get_run_state(run_id: str) -> Optional[_RunState]:
    return _RUNS.get(run_id)


def delete_run(run_id: str) -> bool:
    state = _RUNS.get(run_id)
    if state:
        state.cancel_flag = True
    return metadata.delete_eval_run(run_id)


def cancel_run(run_id: str) -> bool:
    state = _RUNS.get(run_id)
    if state:
        state.cancel_flag = True
        return True
    return False


def start_run(req: EvalRunRequest) -> Dict[str, Any]:
    db_path = pipeline.db_path_for(req.database_id)
    style = pipeline.safe_style_for(req.model_id, req.style_override)

    questions = _load_filtered_questions(req.database_id, req.difficulty_filter, req.limit)
    total = len(questions)
    if total == 0:
        raise EvalError("Filter matches zero questions; nothing to evaluate")

    flags = req.augmentations.model_dump()
    flags["style"] = style
    row = metadata.create_eval_run(
        model_id=req.model_id,
        database_id=req.database_id,
        flags=flags,
        total_questions=total,
    )
    run_id = row["id"]
    _RUNS[run_id] = _RunState(run_id)

    task = asyncio.create_task(_run_async(run_id, req, style, questions))
    _RUNS[run_id].task = task
    return row


def _load_filtered_questions(db_id: str, difficulty_filter: Optional[str],
                             limit: Optional[int]) -> List[Dict[str, Any]]:
    with open(BIRD_DEV_JSON, encoding="utf-8") as f:
        dev_data = json.load(f)
    dev_data = [q for q in dev_data if q["db_id"] == db_id]
    if difficulty_filter:
        wanted = {d.strip().lower() for d in difficulty_filter.split(",")}
        dev_data = [q for q in dev_data if q.get("difficulty", "").lower() in wanted]
    if limit:
        dev_data = dev_data[:limit]
    return dev_data


def count_questions(
    db_id: str, difficulty_filter: Optional[str] = None,
) -> Dict[str, Any]:
    questions = _load_filtered_questions(db_id, difficulty_filter, None)
    by_difficulty: Dict[str, int] = {}
    for q in questions:
        d = q.get("difficulty", "unknown")
        by_difficulty[d] = by_difficulty.get(d, 0) + 1
    return {
        "db_id": db_id,
        "total": len(questions),
        "by_difficulty": by_difficulty,
    }


async def _run_async(run_id: str, req: EvalRunRequest, style: str,
                     questions: List[Dict[str, Any]]):
    state = _RUNS[run_id]
    total = len(questions)
    metadata.update_eval_run(run_id, status="running")

    aug = req.augmentations
    temperature = aug.temperature if aug.temperature is not None else (1.0 if aug.n_samples > 1 else 0.0)
    db_path = pipeline.db_path_for(req.database_id)

    retriever = pipeline.get_few_shot_retriever() if aug.few_shot_k > 0 else None
    per_question_results: List[Dict[str, Any]] = []
    correct = 0
    errors = 0

    t_run_start = time.time()
    try:
        for idx, item in enumerate(questions, start=1):
            if state.cancel_flag:
                metadata.update_eval_run(run_id, status="cancelled",
                                         completed_at=_now_iso())
                await state.event_queue.put({"type": "cancelled", "run_id": run_id})
                return

            t_q_start = time.time()
            qid = item["question_id"]
            question = item["question"]
            evidence = item.get("evidence", "")
            gold_sql = item["SQL"]
            difficulty = item.get("difficulty", "unknown")

            result = await asyncio.to_thread(
                _eval_one,
                req=req, style=style, aug=aug, temperature=temperature,
                db_path=db_path, retriever=retriever,
                question=question, evidence=evidence, gold_sql=gold_sql,
                difficulty=difficulty,
            )
            elapsed = round(time.time() - t_q_start, 2)
            result.update({"question_id": qid, "difficulty": difficulty,
                           "question": question, "gold_sql": gold_sql,
                           "elapsed_s": elapsed})
            per_question_results.append(result)
            if result["correct"]:
                correct += 1
            if result.get("error"):
                errors += 1

            accuracy = round(100 * correct / idx, 2)
            avg_t = (time.time() - t_run_start) / idx
            eta = round(avg_t * (total - idx), 1)

            metadata.update_eval_run(
                run_id, current_question=idx, correct=correct, accuracy=accuracy,
            )
            await state.event_queue.put({
                "type": "progress",
                "run_id": run_id,
                "current": idx, "total": total,
                "correct_so_far": correct,
                "accuracy_so_far": accuracy,
                "eta_seconds": eta,
                "question_id": qid, "difficulty": difficulty,
                "question": question[:80],
                "pred_sql": result.get("pred_sql"),
                "is_correct": result["correct"],
                "elapsed_s": elapsed,
            })

        accuracy = round(100 * correct / total, 2) if total else 0
        breakdown = _difficulty_breakdown(per_question_results)
        summary = {
            "model": req.model_id,
            "style": style,
            "n_samples": aug.n_samples,
            "temperature": temperature,
            "aggregation": "major_voting" if aug.n_samples > 1 else "greedy",
            "self_correct": aug.self_correct,
            "few_shot_k": aug.few_shot_k,
            "schema_link_model": aug.schema_link_model,
            "sql_repair_enabled": aug.sql_repair,
            "difficulty_filter": req.difficulty_filter,
            "db_filter": req.database_id,
            "total": total,
            "correct": correct,
            "accuracy": accuracy,
            "errors": errors,
            "avg_time_s": round(sum(r["elapsed_s"] for r in per_question_results) / total, 2) if total else 0,
            "difficulty_breakdown": breakdown,
            "results": per_question_results,
            "run_id": run_id,
            "run_via": "api",
        }
        RESULTS_DIR.mkdir(exist_ok=True)
        filename = _safe_filename_tag(req.model_id, style, summary)
        out_path = RESULTS_DIR / f"{filename}__{run_id[:8]}.json"
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2)

        metadata.update_eval_run(
            run_id, status="complete", completed_at=_now_iso(),
            result_file_path=str(out_path),
        )
        await state.event_queue.put({
            "type": "complete",
            "run_id": run_id,
            "accuracy": accuracy,
            "correct": correct,
            "total": total,
            "result_file_path": str(out_path),
            "difficulty_breakdown": breakdown,
        })
    except Exception as e:
        metadata.update_eval_run(run_id, status="failed", completed_at=_now_iso())
        await state.event_queue.put({
            "type": "failed",
            "run_id": run_id,
            "error": str(e),
        })


def _eval_one(*, req, style, aug, temperature, db_path, retriever,
              question, evidence, gold_sql, difficulty) -> Dict[str, Any]:
    extractor = pipeline.get_extractor(style)

    column_filter = None
    if aug.schema_link_model and style in ("omnisql", "qwen3_base", "arctic_r1"):
        full_schema = pipeline.get_schema(db_path, question, style)
        column_filter = link_schema(
            aug.schema_link_model, str(db_path), full_schema, question, evidence
        )

    schema = pipeline.get_schema(db_path, question, style, column_filter=column_filter)
    prompt = get_prompt_for_model(
        req.model_id, schema, question, evidence, style_override=req.style_override
    )

    if retriever is not None and aug.few_shot_k > 0:
        shots = retriever.retrieve(question, k=aug.few_shot_k, exclude_db=req.database_id)
        if shots:
            prompt["user"] = format_examples_block(shots) + prompt["user"]

    samples: List[str] = []
    error_msg = ""
    for sample_idx in range(aug.n_samples):
        try:
            seed = sample_idx if aug.n_samples > 1 else None
            if aug.self_correct:
                def _gen(sys_, usr_, _s=seed, _t=temperature):
                    return pipeline.call_ollama(req.model_id, sys_, usr_, temperature=_t, seed=_s)
                sc = generate_with_self_correction(
                    _gen, extractor, str(db_path),
                    prompt["system"], prompt["user"], max_retries=1
                )
                samples.append(sc["sql"])
            else:
                resp = pipeline.call_ollama(req.model_id, prompt["system"], prompt["user"],
                                    temperature=temperature, seed=seed)
                samples.append(extractor(resp))
        except Exception as e:
            error_msg = str(e)
            samples.append("")

    if aug.n_samples > 1:
        pred_sql = major_vote(str(db_path), samples)
    else:
        pred_sql = samples[0] if samples else ""

    if aug.sql_repair and pred_sql:
        pred_sql = repair_sql(pred_sql, str(db_path))

    gold_result = execute_sql(str(db_path), gold_sql)
    pred_result = execute_sql(str(db_path), pred_sql) if pred_sql else None
    is_correct = results_match(pred_result, gold_result)

    return {
        "pred_sql": pred_sql,
        "correct": is_correct,
        "error": error_msg or None,
    }


def _difficulty_breakdown(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    by = {}
    for r in results:
        d = r.get("difficulty", "unknown")
        by.setdefault(d, {"correct": 0, "total": 0})
        by[d]["total"] += 1
        if r["correct"]:
            by[d]["correct"] += 1
    return {
        d: {
            "correct": v["correct"], "total": v["total"],
            "pct": round(100 * v["correct"] / v["total"], 1) if v["total"] else 0,
        }
        for d, v in by.items()
    }
