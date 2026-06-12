from fastapi import APIRouter, HTTPException

from api.schemas.model import ModelInfo, ModelListResponse, ModelDetailResponse
from api.services import llm_service

router = APIRouter(prefix="/api/models", tags=["models"])


@router.get("", response_model=ModelListResponse)
def list_models():
    try:
        models = llm_service.list_models()
    except llm_service.OllamaUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    return ModelListResponse(models=models, total=len(models))


@router.get("/{model_id:path}", response_model=ModelDetailResponse)
def get_model(model_id: str):
    try:
        m = llm_service.get_model(model_id)
    except llm_service.OllamaUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    if m is None:
        raise HTTPException(status_code=404, detail=f"Model '{model_id}' not found")
    raw = llm_service.get_model_raw_info(model_id)
    return ModelDetailResponse(**m.model_dump(), raw_ollama_info=raw)
