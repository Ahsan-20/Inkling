from typing import List, Optional
from pydantic import BaseModel, Field


class ModelInfo(BaseModel):
    id: str
    name: str
    size_gb: float
    default_prompt_style: str
    supports_thinking: bool
    tag: Optional[str] = None


class ModelListResponse(BaseModel):
    models: List[ModelInfo]
    total: int


class ModelDetailResponse(ModelInfo):
    raw_ollama_info: Optional[dict] = None
