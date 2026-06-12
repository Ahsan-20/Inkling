from fastapi import APIRouter

from api import __version__
from api.config import OLLAMA_BASE_URL
from api.schemas.meta import HealthResponse, InfoResponse

router = APIRouter(tags=["meta"])


@router.get("/health", response_model=HealthResponse)
def health():
    return HealthResponse(status="ok", version=__version__)


@router.get("/api/info", response_model=InfoResponse)
def info():
    return InfoResponse(
        version=__version__,
        modes=["usage", "evaluation"],
        features=[
            "models.list",
            "databases.list",
            "databases.schema",
            "databases.preview",
            "chat",
            "chat.augmentations.self_correct",
            "chat.augmentations.few_shot",
            "chat.augmentations.schema_link",
            "chat.augmentations.sql_repair",
            "chat.augmentations.major_voting",
            "chat.safe_mode",
            "sessions.crud",
            "sessions.message_history",
            "sessions.context_aware_chat",
            "prompts.builtin",
            "prompts.custom_crud",
            "databases.upload",
            "databases.delete",
            "eval.runs.crud",
            "eval.runs.websocket_progress",
            "chat.regenerate",
            "chat.error_explanation",
            "chat.websocket_streaming",
            "bookmarks.crud",
        ],
        ollama_url=OLLAMA_BASE_URL,
    )
