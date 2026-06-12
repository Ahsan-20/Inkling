"""Audit script — verify auto-detect, schema rendering, and prompt format for each model."""
from prompt_styles import _detect_style, get_prompt_for_model
from schema_utils import get_schema_for_omnisql, get_schema_ddl

DB = r"E:\fiverr\uni project\Alpha-SQL\data\bird\dev\dev_databases\california_schools\california_schools.sqlite"
Q = "What is the highest eligible free rate for K-12 students in Alameda County?"
EV = "Eligible free rate = Free Meal Count (K-12) / Enrollment (K-12)"

MODELS = [
    ("Arctic-R1",       "a-kore/Arctic-Text2SQL-R1-7B:latest"),
    ("OmniSQL Q4",      "hf.co/mradermacher/OmniSQL-7B-GGUF:Q4_K_M"),
    ("Your 4B finetune","hf.co/lINoRIl/qwen3-4B-text2sql-gguf-q4km:latest"),
    ("Qwen3:8b base",   "qwen3:8b"),
]

EXPECTED_STYLES = {
    "a-kore/Arctic-Text2SQL-R1-7B:latest":          "arctic_r1",
    "hf.co/mradermacher/OmniSQL-7B-GGUF:Q4_K_M":    "omnisql",
    "hf.co/lINoRIl/qwen3-4B-text2sql-gguf-q4km:latest": "qwen3_exact",
    "qwen3:8b":                                     "qwen3_base",  # base model — rich schema + thinking
}

print("=" * 80)
print("STYLE AUTO-DETECT CHECK")
print("=" * 80)
all_ok = True
for label, model in MODELS:
    detected = _detect_style(model)
    expected = EXPECTED_STYLES[model]
    ok = detected == expected
    flag = "OK  " if ok else "FAIL"
    print(f"  [{flag}] {label:<22}  detected={detected:<13}  expected={expected}")
    all_ok &= ok

print()
print("=" * 80)
print("SCHEMA SOURCE CHECK")
print("=" * 80)
for label, model in MODELS:
    style = _detect_style(model)
    if style in ("omnisql", "qwen3_base", "arctic_r1"):
        schema = get_schema_for_omnisql(DB, Q)
        source = "OmniSQL rich (tables.json + descriptions + examples + PK/FK)"
    else:
        schema = get_schema_ddl(DB)
        source = "Qwen3-finetune training format (tables.json with PK inline, no descriptions, no examples)"
    print(f"  {label:<22}  style={style:<13}  schema={source}  chars={len(schema)}")

print()
print("=" * 80)
print("PROMPT STRUCTURE CHECK (first 200 chars of system + user)")
print("=" * 80)
for label, model in MODELS:
    style = _detect_style(model)
    if style in ("omnisql", "qwen3_base", "arctic_r1"):
        schema = get_schema_for_omnisql(DB, Q)
    else:
        schema = get_schema_ddl(DB)
    p = get_prompt_for_model(model, schema, Q, EV)

    print(f"\n--- {label} (style={style}) ---")
    sys_msg = p.get("system") or "(none)"
    print(f"SYSTEM ({len(sys_msg) if sys_msg != '(none)' else 0} chars):")
    print(f"  {sys_msg[:200] if sys_msg != '(none)' else '(no system message)'}")
    print(f"USER first 200 chars:")
    print(f"  {p['user'][:200]}")
    print(f"USER last 150 chars:")
    print(f"  {p['user'][-150:]}")

print()
print("=" * 80)
print(f"AUDIT RESULT: {'ALL CHECKS PASSED' if all_ok else 'FAILURES DETECTED'}")
print("=" * 80)
