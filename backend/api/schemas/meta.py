from typing import List
from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    version: str


class InfoResponse(BaseModel):
    name: str = Field("Inkling Backend")
    version: str
    modes: List[str]
    features: List[str]
    ollama_url: str
