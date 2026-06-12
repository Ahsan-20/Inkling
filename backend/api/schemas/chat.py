from typing import List, Optional, Any
from pydantic import BaseModel, ConfigDict, Field

_NO_PROTECTED = ConfigDict(protected_namespaces=())


class AugmentationOptions(BaseModel):
    self_correct: bool = False
    few_shot_k: int = Field(0, ge=0, le=10)
    schema_link_model: Optional[str] = None
    sql_repair: bool = False
    n_samples: int = Field(1, ge=1, le=16)
    temperature: Optional[float] = Field(None, ge=0.0, le=2.0)


class SafetyOptions(BaseModel):
    safe_mode: bool = True
    query_timeout_s: int = Field(30, ge=1, le=300)
    max_result_rows: int = Field(1000, ge=1, le=10_000)


class ChatRequest(BaseModel):
    model_config = _NO_PROTECTED

    question: str
    model_id: str
    database_id: str

    session_id: Optional[str] = None
    use_context: bool = True
    context_turns: int = Field(3, ge=0, le=10)

    style_override: Optional[str] = None

    augmentations: AugmentationOptions = Field(default_factory=AugmentationOptions)
    safety: SafetyOptions = Field(default_factory=SafetyOptions)

    evidence: Optional[str] = None


class AugmentationsApplied(BaseModel):
    style_used: str
    self_correct: bool
    self_correct_triggered: bool = False
    self_correct_fixed: bool = False
    few_shot_k: int
    few_shot_examples_injected: int = 0
    schema_linker: Optional[str] = None
    schema_linker_filtered_tables: int = 0
    sql_repair: bool
    sql_repair_changed: bool = False
    n_samples: int
    temperature: float


class TimingBreakdown(BaseModel):
    total_s: float
    schema_link_s: float = 0.0
    generation_s: float = 0.0
    execution_s: float = 0.0
    summary_s: float = 0.0


class RegenerateRequest(BaseModel):
    model_config = _NO_PROTECTED

    augmentations: Optional[AugmentationOptions] = None
    use_context: bool = False
    model_id: Optional[str] = None
    style_override: Optional[str] = None


class ChatResponse(BaseModel):
    message_id: Optional[str] = None
    session_id: Optional[str] = None

    sql_generated: str
    sql_executed: str

    result_columns: List[str] = Field(default_factory=list)
    result_rows: List[List[Any]] = Field(default_factory=list)
    result_row_count: int = 0
    result_truncated: bool = False

    natural_answer: str

    applied: AugmentationsApplied
    timing: TimingBreakdown

    error: Optional[str] = None
    error_explanation: Optional[str] = None
    blocked_reason: Optional[str] = None
