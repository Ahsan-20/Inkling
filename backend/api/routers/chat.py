import asyncio
from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect

from api.schemas.chat import ChatRequest, ChatResponse, RegenerateRequest
from api.services import chat_service

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("", response_model=ChatResponse)
def chat(req: ChatRequest):
    try:
        return chat_service.answer_question(req)
    except chat_service.SessionNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except chat_service.DatabaseNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except chat_service.ChatError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/regenerate/{message_id}", response_model=ChatResponse)
def regenerate(message_id: str, overrides: RegenerateRequest = RegenerateRequest()):
    try:
        return chat_service.regenerate(message_id, overrides)
    except chat_service.MessageNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except chat_service.SessionNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except chat_service.DatabaseNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except chat_service.ChatError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


ws_router = APIRouter(tags=["chat"])


@ws_router.websocket("/ws/chat")
async def chat_stream_ws(websocket: WebSocket):
    await websocket.accept()
    try:
        raw = await websocket.receive_json()
    except Exception as exc:
        await websocket.send_json({"type": "error", "detail": f"Invalid initial message: {exc}"})
        await websocket.close()
        return

    try:
        req = ChatRequest(**raw)
    except Exception as exc:
        await websocket.send_json({"type": "error", "detail": f"Invalid ChatRequest: {exc}"})
        await websocket.close()
        return

    queue: asyncio.Queue = asyncio.Queue()
    loop = asyncio.get_running_loop()

    def emit(event: dict) -> None:
        asyncio.run_coroutine_threadsafe(queue.put(event), loop)

    def _run() -> None:
        try:
            chat_service.answer_question(req, emit=emit)
        except chat_service.SessionNotFound as e:
            emit({"type": "error", "detail": str(e), "code": "session_not_found"})
        except chat_service.DatabaseNotFound as e:
            emit({"type": "error", "detail": str(e), "code": "database_not_found"})
        except chat_service.ChatError as e:
            emit({"type": "error", "detail": str(e), "code": "chat_error"})
        except Exception as e:
            emit({"type": "error", "detail": str(e), "code": "internal"})
        finally:
            emit({"type": "__end__"})

    worker = asyncio.create_task(asyncio.to_thread(_run))

    try:
        while True:
            event = await queue.get()
            if event.get("type") == "__end__":
                break
            await websocket.send_json(event)
            if event.get("type") in ("done", "error", "blocked"):
                break
    except WebSocketDisconnect:
        pass
    finally:
        worker.cancel()
        try:
            await websocket.close()
        except Exception:
            pass
