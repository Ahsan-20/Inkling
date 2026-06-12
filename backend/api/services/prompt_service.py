import sys
from pathlib import Path
from typing import List, Optional, Dict, Any

from api.storage import metadata
from api.schemas.prompt import PromptCreate, PromptUpdate, PromptInfo

_BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from prompt_styles import AVAILABLE_STYLES  # noqa: E402


class PromptNotFound(Exception):
    pass


class PromptReadOnly(Exception):
    pass


_BUILTIN_DESC = {
    "omnisql":         "OmniSQL paper's exact prompt (rich schema with example values + CoT)",
    "arctic_r1":       "Arctic-Text2SQL-R1 paper Appendix C prompt (system + database schema)",
    "qwen3_exact":     "Your Qwen3-finetune training format (stripped schema, no thinking)",
    "qwen3_base":      "Rich schema + thinking mode — good for base Qwen3 (no SQL training)",
    "qwen3_think":     "Qwen3 with explicit thinking enabled and SQL-expert system",
    "qwen3_enriched": "Qwen3 with extra FK relationship hints",
    "qwen3_fewshot":  "Qwen3 with 2 in-context examples preceding the question",
}


def list_all(model_id: Optional[str] = None) -> List[PromptInfo]:
    out: List[PromptInfo] = []
    for style_key in AVAILABLE_STYLES:
        out.append(
            PromptInfo(
                id=f"builtin:{style_key}",
                name=style_key,
                description=_BUILTIN_DESC.get(style_key, ""),
                style_base=style_key,
                model_id=None,
                system_prompt=None,
                user_template="(built-in — see prompt_styles.py source)",
                is_builtin=True,
            )
        )
    for row in metadata.list_prompts(model_id=model_id):
        out.append(_to_info(row))
    return out


def get(prompt_id: str) -> Optional[PromptInfo]:
    if prompt_id.startswith("builtin:"):
        style_key = prompt_id.removeprefix("builtin:")
        if style_key not in AVAILABLE_STYLES:
            return None
        return PromptInfo(
            id=prompt_id,
            name=style_key,
            description=_BUILTIN_DESC.get(style_key, ""),
            style_base=style_key,
            model_id=None,
            system_prompt=None,
            user_template="(built-in)",
            is_builtin=True,
        )
    row = metadata.get_prompt(prompt_id)
    return _to_info(row) if row else None


def create(req: PromptCreate) -> PromptInfo:
    row = metadata.create_prompt(
        name=req.name,
        description=req.description,
        style_base=req.style_base,
        model_id=req.model_id,
        system_prompt=req.system_prompt,
        user_template=req.user_template,
    )
    return _to_info(row)


def update(prompt_id: str, req: PromptUpdate) -> Optional[PromptInfo]:
    if prompt_id.startswith("builtin:"):
        raise PromptReadOnly("Builtin prompts are read-only — create a copy to customize")
    fields = req.model_dump(exclude_none=True)
    row = metadata.update_prompt(prompt_id, **fields)
    return _to_info(row) if row else None


def delete(prompt_id: str) -> bool:
    if prompt_id.startswith("builtin:"):
        raise PromptReadOnly("Builtin prompts cannot be deleted")
    return metadata.delete_prompt(prompt_id)


def _to_info(row: Dict[str, Any]) -> PromptInfo:
    return PromptInfo(
        id=row["id"],
        name=row["name"],
        description=row.get("description"),
        style_base=row.get("style_base"),
        model_id=row.get("model_id"),
        system_prompt=row.get("system_prompt"),
        user_template=row["user_template"],
        is_builtin=False,
        created_at=row.get("created_at"),
        updated_at=row.get("updated_at"),
    )
