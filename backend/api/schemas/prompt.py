from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field

_NO_PROTECTED = ConfigDict(protected_namespaces=())


class PromptBase(BaseModel):
    model_config = _NO_PROTECTED

    name: str
    description: Optional[str] = None
    style_base: Optional[str] = None
    model_id: Optional[str] = None
    system_prompt: Optional[str] = None
    user_template: str


class PromptCreate(PromptBase):
    pass


class PromptUpdate(BaseModel):
    model_config = _NO_PROTECTED

    name: Optional[str] = None
    description: Optional[str] = None
    style_base: Optional[str] = None
    model_id: Optional[str] = None
    system_prompt: Optional[str] = None
    user_template: Optional[str] = None


class PromptInfo(PromptBase):
    id: str
    is_builtin: bool
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class PromptListResponse(BaseModel):
    prompts: List[PromptInfo]
    total: int
