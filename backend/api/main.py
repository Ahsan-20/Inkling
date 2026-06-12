from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api import __version__
from api.config import CORS_ORIGINS
from api.routers import (
    meta, models, databases, chat, sessions, prompts, bookmarks,
    eval as eval_router,
)


def create_app() -> FastAPI:
    app = FastAPI(
        title="Inkling Backend",
        description=(
            "Local text-to-SQL assistant with chat and evaluation modes. "
            "Privacy-preserving: all inference runs locally via Ollama."
        ),
        version=__version__,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(meta.router)
    app.include_router(models.router)
    app.include_router(databases.router)
    app.include_router(chat.router)
    app.include_router(sessions.router)
    app.include_router(prompts.router)
    app.include_router(bookmarks.router)
    app.include_router(chat.ws_router)
    app.include_router(eval_router.router)
    app.include_router(eval_router.ws_router)

    return app


app = create_app()
