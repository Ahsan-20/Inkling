from typing import List, Optional, Any
from pydantic import BaseModel, ConfigDict, Field

from api.schemas.chat import AugmentationOptions

_NO_PROTECTED = ConfigDict(protected_namespaces=())


class SessionCreate(BaseModel):
    model_config = _NO_PROTECTED

    name: Optional[str] = None
    model_id: str
    database_id: str
    prompt_id: Optional[str] = None
    style_override: Optional[str] = None
    augmentations: Optional[AugmentationOptions] = None


class SessionUpdate(BaseModel):
    model_config = _NO_PROTECTED

    name: Optional[str] = None
    model_id: Optional[str] = None
    database_id: Optional[str] = None
    prompt_id: Optional[str] = None
    style_override: Optional[str] = None
    augmentations: Optional[AugmentationOptions] = None


class SessionSummary(BaseModel):
    model_config = _NO_PROTECTED

    id: str
    name: str
    model_id: str
    database_id: str
    prompt_id: Optional[str] = None
    style_override: Optional[str] = None
    augmentations: Optional[AugmentationOptions] = None
    created_at: str
    updated_at: str


class SessionListResponse(BaseModel):
    sessions: List[SessionSummary]
    total: int


class MessageSummary(BaseModel):
    id: str
    session_id: str
    question: str
    sql_generated: Optional[str] = None
    sql_executed: Optional[str] = None
    result_columns: List[str] = Field(default_factory=list)
    result_rows: List[List[Any]] = Field(default_factory=list)
    result_row_count: int = 0
    result_truncated: bool = False
    natural_answer: Optional[str] = None
    applied: Optional[dict] = None
    error: Optional[str] = None
    error_explanation: Optional[str] = None
    blocked_reason: Optional[str] = None
    created_at: str


class SessionDetailResponse(SessionSummary):
    messages: List[MessageSummary]
