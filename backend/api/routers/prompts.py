from fastapi import APIRouter, HTTPException, Query

from api.schemas.prompt import (
    PromptCreate, PromptUpdate, PromptInfo, PromptListResponse,
)
from api.services import prompt_service

router = APIRouter(prefix="/api/prompts", tags=["prompts"])


@router.get("", response_model=PromptListResponse)
def list_prompts(
    model_id: str = Query(None, description="Filter to prompts applicable to this model"),
):
    prompts = prompt_service.list_all(model_id=model_id)
    return PromptListResponse(prompts=prompts, total=len(prompts))


@router.get("/{prompt_id:path}", response_model=PromptInfo)
def get_prompt(prompt_id: str):
    p = prompt_service.get(prompt_id)
    if p is None:
        raise HTTPException(status_code=404, detail=f"Prompt '{prompt_id}' not found")
    return p


@router.post("", response_model=PromptInfo)
def create_prompt(req: PromptCreate):
    return prompt_service.create(req)


@router.put("/{prompt_id}", response_model=PromptInfo)
def update_prompt(prompt_id: str, req: PromptUpdate):
    try:
        updated = prompt_service.update(prompt_id, req)
    except prompt_service.PromptReadOnly as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    if updated is None:
        raise HTTPException(status_code=404, detail=f"Prompt '{prompt_id}' not found")
    return updated


@router.delete("/{prompt_id}")
def delete_prompt(prompt_id: str):
    try:
        deleted = prompt_service.delete(prompt_id)
    except prompt_service.PromptReadOnly as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Prompt '{prompt_id}' not found")
    return {"deleted": True, "id": prompt_id}
