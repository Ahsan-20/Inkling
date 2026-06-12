from typing import List, Optional, Any, Dict
from pydantic import BaseModel, ConfigDict, Field

from api.schemas.chat import AugmentationOptions

_NO_PROTECTED = ConfigDict(protected_namespaces=())


class EvalRunRequest(BaseModel):
    model_config = _NO_PROTECTED

    model_id: str
    database_id: str

    difficulty_filter: Optional[str] = None
    limit: Optional[int] = Field(None, ge=1, le=2000)

    style_override: Optional[str] = None

    augmentations: AugmentationOptions = Field(default_factory=AugmentationOptions)


class EvalProgressEvent(BaseModel):
    type: str = "progress"
    run_id: str
    current: int
    total: int
    correct_so_far: int
    accuracy_so_far: float
    eta_seconds: Optional[float] = None

    question_id: Optional[int] = None
    difficulty: Optional[str] = None
    question: Optional[str] = None
    pred_sql: Optional[str] = None
    is_correct: Optional[bool] = None
    elapsed_s: Optional[float] = None


class DifficultyStats(BaseModel):
    correct: int
    total: int
    pct: float


class EvalRunSummary(BaseModel):
    model_config = _NO_PROTECTED

    id: str
    model_id: str
    database_id: str
    status: str
    total_questions: Optional[int] = None
    current_question: Optional[int] = None
    correct: Optional[int] = None
    accuracy: Optional[float] = None
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    flags: Optional[Dict[str, Any]] = None


class EvalRunListResponse(BaseModel):
    runs: List[EvalRunSummary]
    total: int


class EvalRunDetail(EvalRunSummary):
    result_file_path: Optional[str] = None
    difficulty_breakdown: Optional[Dict[str, DifficultyStats]] = None
    avg_time_s: Optional[float] = None
    errors: Optional[int] = None
    per_question: Optional[List[Dict[str, Any]]] = None


class EvalRunStatusResponse(BaseModel):
    id: str
    status: str
    current: int = 0
    total: int = 0
    correct: int = 0
    accuracy: float = 0.0
    eta_seconds: Optional[float] = None
