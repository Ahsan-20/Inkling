import re
import sys
import sqlite3
import time
from pathlib import Path
from typing import Optional, List, Any, Tuple, Callable

from api.schemas.chat import (
    ChatRequest, ChatResponse, AugmentationsApplied, TimingBreakdown,
    AugmentationOptions, RegenerateRequest,
)
from api.services import summarize_service, pipeline, classifier_service
from api.storage import metadata

_BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from prompt_styles import get_prompt_for_model, _detect_style, AVAILABLE_STYLES  # noqa: E402
from sql_repair import repair_sql                                                # noqa: E402
from schema_linking import link_schema                                           # noqa: E402
from self_correction import generate_with_self_correction                        # noqa: E402
from few_shot import format_examples_block                                       # noqa: E402


class ChatError(Exception):
    pass


DatabaseNotFound = pipeline.DatabaseNotFound


class SessionNotFound(ChatError):
    pass


class MessageNotFound(ChatError):
    pass


EmitFn = Callable[[dict], None]


def _format_context_from_history(messages: List[dict]) -> str:
    if not messages:
        return ""
    lines = ["Recent conversation history (for context):"]
    for m in messages:
        q = m.get("question", "").strip()
        sql = (m.get("sql_executed") or m.get("sql_generated") or "").strip()
        ans = (m.get("natural_answer") or "").strip()
        if not q:
            continue
        lines.append(f"Q: {q}")
        if sql:
            lines.append(f"SQL: {sql}")
        if ans:
            lines.append(f"A: {ans}")
        lines.append("")
    lines.append("--- End of history. Now answer the next question. ---\n")
    return "\n".join(lines)


_DESTRUCTIVE_RE = re.compile(
    r"\b(DROP|DELETE|UPDATE|ALTER|TRUNCATE|INSERT|REPLACE|CREATE|GRANT|REVOKE)\b",
    re.IGNORECASE,
)


def _is_destructive(sql: str) -> bool:
    no_strings = re.sub(r"'(?:[^']|'')*'", "''", sql)
    return bool(_DESTRUCTIVE_RE.search(no_strings))


def _execute_sql(db_path: Path, sql: str, timeout_s: int, max_rows: int
                 ) -> Tuple[List[str], List[List[Any]], int, bool, Optional[str]]:
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=timeout_s)
        conn.text_factory = lambda b: b.decode(errors="replace") if isinstance(b, bytes) else b
        cur = conn.cursor()
        cur.execute("BEGIN TRANSACTION;")
        cur.execute(sql)
        all_rows = cur.fetchmany(max_rows + 1)
        columns = [d[0] for d in cur.description] if cur.description else []
        cur.execute("ROLLBACK")
        conn.close()

        truncated = len(all_rows) > max_rows
        rows = all_rows[:max_rows]
        return columns, [list(r) for r in rows], len(rows), truncated, None
    except Exception as e:
        return [], [], 0, False, str(e)


def _noop_emit(event: dict) -> None:
    return None


def answer_question(req: ChatRequest, emit: Optional[EmitFn] = None) -> ChatResponse:
    _emit: EmitFn = emit or _noop_emit
    t_start = time.time()

    session = None
    if req.session_id:
        session = metadata.get_session(req.session_id)
        if session is None:
            raise SessionNotFound(f"Session '{req.session_id}' not found")

    db_path = pipeline.db_path_for(req.database_id)

    _emit({"type": "stage", "stage": "classifying"})
    mode = classifier_service.classify_question(req.question, db_path)
    _emit({"type": "mode_chosen", "mode": mode})

    if mode == "general":
        return _answer_general(req, _emit, t_start)

    style = pipeline.safe_style_for(req.model_id, req.style_override)
    extractor = pipeline.get_extractor(style)

    aug = req.augmentations
    safety = req.safety
    temperature = aug.temperature if aug.temperature is not None else (1.0 if aug.n_samples > 1 else 0.0)

    applied = AugmentationsApplied(
        style_used=style,
        self_correct=aug.self_correct,
        few_shot_k=aug.few_shot_k,
        schema_linker=aug.schema_link_model,
        sql_repair=aug.sql_repair,
        n_samples=aug.n_samples,
        temperature=temperature,
    )
    timing = TimingBreakdown(total_s=0.0)

    column_filter = None
    if aug.schema_link_model and style in ("omnisql", "qwen3_base", "arctic_r1"):
        _emit({"type": "stage", "stage": "schema_linking"})
        t0 = time.time()
        full_schema = pipeline.get_schema(db_path, req.question, style)
        column_filter = link_schema(
            aug.schema_link_model, str(db_path),
            full_schema, req.question, req.evidence or ""
        )
        timing.schema_link_s = round(time.time() - t0, 3)
        if column_filter:
            applied.schema_linker_filtered_tables = len(column_filter)

    schema_ddl = pipeline.get_schema(db_path, req.question, style, column_filter=column_filter)
    prompt = get_prompt_for_model(
        req.model_id, schema_ddl, req.question, req.evidence or "",
        style_override=req.style_override,
    )

    if aug.few_shot_k > 0:
        retriever = pipeline.get_few_shot_retriever()
        shots = retriever.retrieve(req.question, k=aug.few_shot_k, exclude_db=req.database_id)
        if shots:
            prompt["user"] = format_examples_block(shots) + prompt["user"]
            applied.few_shot_examples_injected = len(shots)

    if req.session_id and req.use_context and req.context_turns > 0:
        recent = metadata.get_recent_messages(req.session_id, n=req.context_turns)
        if recent:
            ctx_block = _format_context_from_history(recent)
            prompt["user"] = ctx_block + prompt["user"]

    _emit({"type": "stage", "stage": "generating", "n_samples": aug.n_samples})
    t_gen = time.time()
    samples: List[str] = []
    for i in range(aug.n_samples):
        seed = i if aug.n_samples > 1 else None
        if aug.self_correct:
            def _gen(sys_, usr_, _s=seed, _t=temperature):
                return pipeline.call_ollama(req.model_id, sys_, usr_, temperature=_t, seed=_s)
            sc = generate_with_self_correction(
                _gen, extractor, str(db_path),
                prompt["system"], prompt["user"], max_retries=1
            )
            samples.append(sc["sql"])
            if sc.get("retried"):
                applied.self_correct_triggered = True
            if sc.get("retried") and sc["attempts"] and not sc["attempts"][-1].get("error"):
                applied.self_correct_fixed = True
        else:
            resp = pipeline.call_ollama(req.model_id, prompt["system"], prompt["user"],
                                temperature=temperature, seed=seed)
            samples.append(extractor(resp))
    timing.generation_s = round(time.time() - t_gen, 3)

    if aug.n_samples > 1:
        from sql_utils import major_vote
        sql_generated = major_vote(str(db_path), samples)
    else:
        sql_generated = samples[0] if samples else ""

    sql_executed = sql_generated
    if aug.sql_repair and sql_generated:
        sql_executed = repair_sql(sql_generated, str(db_path))
        if sql_executed != sql_generated:
            applied.sql_repair_changed = True

    _emit({"type": "sql_ready", "sql_generated": sql_generated, "sql_executed": sql_executed})

    if safety.safe_mode and sql_executed and _is_destructive(sql_executed):
        blocked = ChatResponse(
            session_id=req.session_id,
            sql_generated=sql_generated,
            sql_executed=sql_executed,
            natural_answer="Refused: the generated SQL contains a destructive operation. "
                           "Disable safe-mode to allow it.",
            applied=applied,
            timing=TimingBreakdown(total_s=round(time.time() - t_start, 3)),
            blocked_reason="destructive_sql",
        )
        if req.session_id:
            saved = _persist_message(req, blocked)
            blocked.message_id = saved["id"]
        _emit({"type": "blocked", "reason": "destructive_sql"})
        return blocked

    _emit({"type": "stage", "stage": "executing"})
    t_exec = time.time()
    columns, rows, row_count, truncated, exec_error = _execute_sql(
        db_path, sql_executed,
        timeout_s=safety.query_timeout_s,
        max_rows=safety.max_result_rows,
    )
    timing.execution_s = round(time.time() - t_exec, 3)

    if exec_error:
        _emit({"type": "stage", "stage": "explaining_error"})
        explanation = None
        try:
            explanation = summarize_service.explain_sql_error(
                question=req.question,
                sql=sql_executed,
                error=exec_error,
                schema_ddl=schema_ddl,
                model_id=req.model_id,
            )
        except Exception as e:
            explanation = f"(Could not generate explanation: {e})"

        timing.total_s = round(time.time() - t_start, 3)
        failed = ChatResponse(
            session_id=req.session_id,
            sql_generated=sql_generated,
            sql_executed=sql_executed,
            result_columns=[], result_rows=[], result_row_count=0,
            natural_answer=explanation or f"The SQL failed to execute: {exec_error}",
            applied=applied,
            timing=timing,
            error=exec_error,
            error_explanation=explanation,
        )
        if req.session_id:
            saved = _persist_message(req, failed)
            failed.message_id = saved["id"]
        _emit({"type": "error_result", "error": exec_error, "explanation": explanation})
        return failed

    _emit({
        "type": "rows_ready",
        "columns": columns,
        "rows": rows,
        "row_count": row_count,
        "truncated": truncated,
    })

    _emit({"type": "stage", "stage": "summarizing"})
    t_sum = time.time()
    nl_answer_parts: List[str] = []
    try:
        if emit is not None:
            for token in summarize_service.summarize_stream(
                question=req.question,
                sql=sql_executed,
                columns=columns,
                rows=rows,
                model_id=req.model_id,
            ):
                nl_answer_parts.append(token)
                _emit({"type": "summary_token", "text": token})
            nl_answer = summarize_service._clean_summary("".join(nl_answer_parts))
        else:
            nl_answer = summarize_service.summarize(
                question=req.question,
                sql=sql_executed,
                columns=columns,
                rows=rows,
                model_id=req.model_id,
            )
    except Exception as e:
        nl_answer = f"(Could not generate summary: {e})"
    timing.summary_s = round(time.time() - t_sum, 3)

    timing.total_s = round(time.time() - t_start, 3)
    response = ChatResponse(
        session_id=req.session_id,
        sql_generated=sql_generated,
        sql_executed=sql_executed,
        result_columns=columns,
        result_rows=rows,
        result_row_count=row_count,
        result_truncated=truncated,
        natural_answer=nl_answer,
        applied=applied,
        timing=timing,
    )

    if req.session_id:
        saved = _persist_message(req, response)
        response.message_id = saved["id"]

    _emit({"type": "done", "response": response.model_dump()})
    return response


def _answer_general(
    req: ChatRequest, _emit: EmitFn, t_start: float,
) -> ChatResponse:
    applied = AugmentationsApplied(
        style_used="general_chat",
        self_correct=False,
        few_shot_k=0,
        sql_repair=False,
        n_samples=1,
        temperature=0.5,
    )
    timing = TimingBreakdown(total_s=0.0)

    _emit({"type": "stage", "stage": "summarizing"})
    t_sum = time.time()

    answer_parts: List[str] = []
    try:
        for token in summarize_service.general_chat_stream(req.question):
            answer_parts.append(token)
            _emit({"type": "summary_token", "text": token})
        nl_answer = summarize_service._clean_summary("".join(answer_parts))
    except Exception as e:
        nl_answer = f"(Could not generate a response: {e})"
    timing.summary_s = round(time.time() - t_sum, 3)
    timing.total_s = round(time.time() - t_start, 3)

    response = ChatResponse(
        session_id=req.session_id,
        sql_generated="",
        sql_executed="",
        result_columns=[],
        result_rows=[],
        result_row_count=0,
        result_truncated=False,
        natural_answer=nl_answer,
        applied=applied,
        timing=timing,
    )

    if req.session_id:
        saved = _persist_message(req, response)
        response.message_id = saved["id"]

    _emit({"type": "done", "response": response.model_dump()})
    return response


def regenerate(message_id: str, overrides: RegenerateRequest) -> ChatResponse:
    msg = metadata.get_message(message_id)
    if msg is None:
        raise MessageNotFound(f"Message '{message_id}' not found")

    session = metadata.get_session(msg["session_id"])
    if session is None:
        raise SessionNotFound(f"Session '{msg['session_id']}' not found")

    if overrides.augmentations is not None:
        aug = overrides.augmentations
    elif session.get("augmentations"):
        aug = AugmentationOptions(**session["augmentations"])
    else:
        aug = AugmentationOptions()

    req = ChatRequest(
        question=msg["question"],
        model_id=overrides.model_id or session["model_id"],
        database_id=session["database_id"],
        session_id=msg["session_id"],
        use_context=overrides.use_context,
        style_override=overrides.style_override or session.get("style_override"),
        augmentations=aug,
    )
    return answer_question(req)


def _persist_message(req: ChatRequest, response: ChatResponse) -> dict:
    payload = {
        "question": req.question,
        "sql_generated": response.sql_generated,
        "sql_executed": response.sql_executed,
        "result_columns": response.result_columns,
        "result_rows": response.result_rows,
        "result_row_count": response.result_row_count,
        "result_truncated": response.result_truncated,
        "natural_answer": response.natural_answer,
        "elapsed_total_s":      response.timing.total_s,
        "elapsed_generation_s": response.timing.generation_s,
        "elapsed_execution_s":  response.timing.execution_s,
        "elapsed_summary_s":    response.timing.summary_s,
        "applied": response.applied.model_dump(),
        "error": response.error,
        "error_explanation": response.error_explanation,
        "blocked_reason": response.blocked_reason,
    }
    return metadata.add_message(req.session_id, payload)
