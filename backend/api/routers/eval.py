import asyncio
from typing import Optional
from fastapi import APIRouter, HTTPException, Query, WebSocket, WebSocketDisconnect

from api.schemas.eval import (
    EvalRunRequest, EvalRunSummary, EvalRunDetail,
    EvalRunListResponse, EvalRunStatusResponse,
)
from api.services import eval_service

router = APIRouter(prefix="/api/eval", tags=["evaluation"])


@router.get("/preview")
def preview_eval(db_id: str, difficulty_filter: Optional[str] = None):
    try:
        return eval_service.count_questions(db_id, difficulty_filter)
    except FileNotFoundError:
        raise HTTPException(status_code=503, detail="BIRD dev set not configured on this server")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/runs", response_model=EvalRunSummary)
async def start_eval_run(req: EvalRunRequest):
    try:
        row = eval_service.start_run(req)
    except eval_service.DatabaseNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except eval_service.EvalError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return _row_to_summary(row)


@router.get("/runs", response_model=EvalRunListResponse)
def list_runs(limit: int = Query(100, ge=1, le=500)):
    rows = eval_service.list_runs(limit=limit)
    summaries = [_row_to_summary(r) for r in rows]
    return EvalRunListResponse(runs=summaries, total=len(summaries))


@router.get("/runs/{run_id}", response_model=EvalRunDetail)
def get_run(run_id: str):
    row = eval_service.get_run_with_results(run_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found")
    return _row_to_detail(row)


@router.get("/runs/{run_id}/status", response_model=EvalRunStatusResponse)
def get_status(run_id: str):
    row = eval_service.get_run(run_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found")
    return EvalRunStatusResponse(
        id=row["id"], status=row["status"],
        current=row.get("current_question") or 0,
        total=row.get("total_questions") or 0,
        correct=row.get("correct") or 0,
        accuracy=row.get("accuracy") or 0.0,
    )


@router.delete("/runs/{run_id}")
def delete_run(run_id: str):
    if not eval_service.delete_run(run_id):
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found")
    return {"deleted": True, "id": run_id}


def _row_to_summary(row) -> EvalRunSummary:
    return EvalRunSummary(
        id=row["id"],
        model_id=row["model_id"],
        database_id=row["database_id"],
        status=row["status"],
        total_questions=row.get("total_questions"),
        current_question=row.get("current_question"),
        correct=row.get("correct"),
        accuracy=row.get("accuracy"),
        started_at=row.get("started_at"),
        completed_at=row.get("completed_at"),
        flags=row.get("flags"),
    )


def _row_to_detail(row) -> EvalRunDetail:
    base = _row_to_summary(row).model_dump()
    return EvalRunDetail(
        **base,
        result_file_path=row.get("result_file_path"),
        difficulty_breakdown=row.get("difficulty_breakdown"),
        avg_time_s=row.get("avg_time_s"),
        errors=row.get("errors"),
        per_question=row.get("per_question"),
    )


ws_router = APIRouter(tags=["evaluation"])


@ws_router.websocket("/ws/eval/{run_id}")
async def eval_progress_ws(websocket: WebSocket, run_id: str):
    await websocket.accept()

    state = eval_service.get_run_state(run_id)
    if state is None:
        await websocket.send_json({"type": "error", "detail": "Run not active (already finished, cancelled, or never existed)"})
        await websocket.close()
        return

    try:
        while True:
            try:
                event = await asyncio.wait_for(state.event_queue.get(), timeout=30)
                await websocket.send_json(event)
                if event.get("type") in ("complete", "cancelled", "failed"):
                    break
            except asyncio.TimeoutError:
                await websocket.send_json({"type": "heartbeat", "run_id": run_id})
    except WebSocketDisconnect:
        pass
    finally:
        try:
            await websocket.close()
        except Exception:
            pass
