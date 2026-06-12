"""
Prompt style builders for each model/training regime.

Your finetuned Qwen3 models were trained on Clinton/Text-to-sql-v1 with:
  - System: "You are a text-to-SQL assistant... Output ONLY the SQL query."
  - User:   "Schema:\n{DDL}\n\nHint: {hint}\n\nQuestion: {question}"
  - Output: Raw SQL, no code block, no CoT, thinking disabled

OmniSQL was trained on SynSQL-2.5M with:
  - Long Task Overview prompt
  - Output: SQL inside ```sql ... ``` code block, with CoT reasoning
"""

import re


# ─── Schema helpers ─────────────────────────────────────────────────────────────

def simplify_ddl(ddl: str) -> str:
    """
    Strip verbose annotations from BIRD DDL so it looks like the
    Clinton/Text-to-sql-v1 training data your model was finetuned on.
    Removes: inline comments, AUTOINCREMENT, multi-line comments.
    """
    # Remove -- line comments
    ddl = re.sub(r"--[^\n]*", "", ddl)
    # Remove /* */ block comments
    ddl = re.sub(r"/\*.*?\*/", "", ddl, flags=re.DOTALL)
    # Remove AUTOINCREMENT (not in SQLite standard, sometimes breaks)
    ddl = re.sub(r"\bAUTOINCREMENT\b", "", ddl, flags=re.IGNORECASE)
    # Collapse multiple blank lines
    ddl = re.sub(r"\n{3,}", "\n\n", ddl)
    return ddl.strip()


# ─── Style A: Exact training format, no thinking ─────────────────────────────
# This is the safest — matches Clinton/Text-to-sql-v1 training exactly.
# Model outputs raw SQL with no code block.
SYSTEM_QWEN3 = (
    "You are a text-to-SQL assistant. Given a database schema and a "
    "natural language question, generate the correct SQL query. "
    "Output ONLY the SQL query, nothing else."
)

def build_qwen3_exact(schema_ddl: str, question: str, evidence: str = "") -> dict:
    """
    Exact format the model was trained on (BIRD finetuning notebook format).
    Returns {system, user} dict.
    /no_think appended to suppress Qwen3 thinking tokens at inference —
    matches enable_thinking=False used during training.
    Schema is NOT simplified — BIRD DDL was used as-is during training.
    """
    parts = [f"Schema:\n{schema_ddl.strip()}"]
    if evidence and evidence.strip():
        parts.append(f"Hint: {evidence.strip()}")
    parts.append(f"Question: {question.strip()}")

    user_msg = "\n\n".join(parts) + "\n\n/no_think"
    return {"system": SYSTEM_QWEN3, "user": user_msg}


# ─── Style B: Training format + thinking enabled ─────────────────────────────
# Lets Qwen3 think before answering. Useful for moderate/challenging queries.
# Thinking tokens (<think>...</think>) are stripped by the evaluator.
SYSTEM_QWEN3_THINK = (
    "You are a text-to-SQL expert. Given a database schema and a natural language question, "
    "reason carefully about the schema structure and relationships, then generate "
    "the correct SQLite SQL query. Output ONLY the final SQL query after your reasoning."
)

def build_qwen3_thinking(schema_ddl: str, question: str, evidence: str = "") -> dict:
    """
    Same structure but with /think to enable Qwen3 chain-of-thought.
    The response will have <think>...</think> before the SQL — strip it in extraction.
    """
    schema = simplify_ddl(schema_ddl)
    parts = [f"Schema:\n{schema}"]
    if evidence and evidence.strip():
        parts.append(f"Hint: {evidence.strip()}")
    parts.append(f"Question: {question.strip()}")

    user_msg = "\n\n".join(parts) + "\n\n/think"
    return {"system": SYSTEM_QWEN3_THINK, "user": user_msg}


# ─── Style C: Schema-enriched format (for harder BIRD queries) ───────────────
# Adds a brief schema summary after the DDL to help the model understand
# table relationships — compensates for BIRD's complex multi-table schemas
# which weren't well-represented in Clinton/Text-to-sql-v1.
SYSTEM_QWEN3_ENRICHED = (
    "You are a text-to-SQL assistant specializing in SQLite. "
    "Given a database schema and a question, generate a correct SQL query. "
    "Pay close attention to JOIN conditions and column names. "
    "Output ONLY the SQL query, nothing else."
)

def build_qwen3_enriched(schema_ddl: str, question: str, evidence: str = "",
                         fk_hints: str = "") -> dict:
    """
    Adds FK/relationship hints after schema to help the model join correctly.
    Pass fk_hints as a short string like:
      "frpm.CDSCode → schools.CDSCode; satscores.cds → schools.CDSCode"
    """
    schema = simplify_ddl(schema_ddl)
    parts = [f"Schema:\n{schema}"]
    if fk_hints and fk_hints.strip():
        parts.append(f"Key relationships:\n{fk_hints.strip()}")
    if evidence and evidence.strip():
        parts.append(f"Hint: {evidence.strip()}")
    parts.append(f"Question: {question.strip()}")

    user_msg = "\n\n".join(parts) + "\n\n/no_think"
    return {"system": SYSTEM_QWEN3_ENRICHED, "user": user_msg}


# ─── Style D: Few-shot format ─────────────────────────────────────────────────
# Adds 2 BIRD-style examples in the user message before the actual question.
# Helps the model understand the expected SQL style for complex schemas.
FEW_SHOT_EXAMPLES = """Example 1:
Schema:
CREATE TABLE frpm (CDSCode TEXT PRIMARY KEY, `County Name` TEXT, `Free Meal Count (K-12)` REAL, `Enrollment (K-12)` REAL)

Question: What is the highest eligible free rate for K-12 students?

SQL: SELECT MAX(`Free Meal Count (K-12)` / `Enrollment (K-12)`) FROM frpm

---

Example 2:
Schema:
CREATE TABLE schools (CDSCode TEXT, School TEXT, City TEXT, Zip TEXT)
CREATE TABLE frpm (CDSCode TEXT, `Charter School (Y/N)` INTEGER)

Question: List the zip codes of all charter schools.

SQL: SELECT schools.Zip FROM schools JOIN frpm ON schools.CDSCode = frpm.CDSCode WHERE frpm.`Charter School (Y/N)` = 1

---
"""

def build_qwen3_fewshot(schema_ddl: str, question: str, evidence: str = "") -> dict:
    """
    Includes 2 in-context examples before the actual question.
    Useful when your model struggles with multi-table JOINs.
    """
    schema = simplify_ddl(schema_ddl)
    parts_after_examples = [f"Schema:\n{schema}"]
    if evidence and evidence.strip():
        parts_after_examples.append(f"Hint: {evidence.strip()}")
    parts_after_examples.append(f"Question: {question.strip()}")

    user_msg = FEW_SHOT_EXAMPLES + "\n".join(parts_after_examples) + "\n\nSQL:"
    return {"system": SYSTEM_QWEN3, "user": user_msg}


# ─── Style F: Qwen3 base model (no SQL finetune) ─────────────────────────────
# Uses rich OmniSQL-style schema (descriptions + examples + PK/FK).
# Enables thinking mode — base Qwen3 reasons well and needs it for SQL.
# Includes a clear SQL-expert system prompt for instruction following.
SYSTEM_QWEN3_BASE = (
    "You are an expert SQLite SQL writer. Given a database schema and a "
    "natural language question, reason through the schema, identify the relevant "
    "tables, columns, and join keys, then produce a single correct SQL query. "
    "Always wrap your final SQL in a ```sql ... ``` code block."
)


def build_qwen3_base(schema_ddl: str, question: str, evidence: str = "") -> dict:
    """
    For vanilla Qwen3 (e.g. qwen3:8b) with NO text-to-SQL finetuning.
    Lets the model think (no /no_think) and gives a strong system prompt.
    Expects schema_ddl to be the rich OmniSQL-format schema (set in evaluate.py).
    """
    if evidence and evidence.strip():
        question_text = evidence.strip() + "\n" + question.strip()
    else:
        question_text = question.strip()

    user_msg = f"""Database Engine: SQLite

Database Schema:
{schema_ddl}

Question:
{question_text}

Instructions:
- Use only columns and tables that exist in the schema above.
- Pay attention to the column descriptions and example values when choosing identifiers.
- Wrap the final SQL in a ```sql ... ``` code block."""

    return {"system": SYSTEM_QWEN3_BASE, "user": user_msg}


# ─── Style G: Arctic-R1 format (exact match to paper Appendix C) ─────────────
# Arctic-Text2SQL-R1 was RL-trained on a SPECIFIC prompt that differs from
# OmniSQL's: it uses a system+user split and expects <think>/<answer> tag output.
# Using their exact format helps the model fall into its trained pattern.
ARCTIC_SYSTEM = (
    "You are a data science expert. Below, you are provided with a database "
    "schema and a natural language question. Your task is to understand the "
    "schema and generate a valid SQL query to answer the question."
)


def build_arctic_r1(schema_ddl: str, question: str, evidence: str = "") -> dict:
    """
    Verbatim from Arctic-Text2SQL-R1 paper Appendix C.
    Model was RL-trained to respond with <think>...</think><answer>...</answer>;
    we don't need to ask for that explicitly — the trained model produces it.
    """
    if evidence and evidence.strip():
        question_text = evidence.strip() + "\n" + question.strip()
    else:
        question_text = question.strip()

    user_msg = (
        f"Database Engine: SQLite\n"
        f"Database Schema: {schema_ddl}\n"
        f"Question: {question_text}"
    )
    return {"system": ARCTIC_SYSTEM, "user": user_msg}


# ─── Style E: OmniSQL format (use for OmniSQL-7B model only) ─────────────────
def build_omnisql(schema_ddl: str, question: str, evidence: str = "") -> dict:
    """
    OmniSQL's exact prompt format from process_dataset.py.
    Evidence is PREPENDED before the question (line 368-371 of process_dataset.py):
        question = evidence + "\\n" + question  (if evidence non-empty)
    Returns None for system — OmniSQL was trained with user-only messages.
    """
    if evidence and evidence.strip():
        question_text = evidence.strip() + "\n" + question.strip()
    else:
        question_text = question.strip()

    user_msg = f"""Task Overview:
You are a data science expert. Below, you are provided with a database schema and a natural language question. Your task is to understand the schema and generate a valid SQL query to answer the question.

Database Engine:
SQLite

Database Schema:
{schema_ddl}
This schema describes the database's structure, including tables, columns, primary keys, foreign keys, and any relevant relationships or constraints.

Question:
{question_text}

Instructions:
- Make sure you only output the information that is asked in the question. If the question asks for a specific column, make sure to only include that column in the SELECT clause, nothing more.
- The generated query should return all of the information asked in the question without any missing or extra information.
- Before generating the final SQL query, please think through the steps of how to write the query.

Output Format:
In your answer, please enclose the generated SQL query in a code block:
```sql
-- Your SQL query
```

Take a deep breath and think step by step to find the correct SQL query."""

    return {"system": None, "user": user_msg}


# ─── Registry: model name → default prompt style ─────────────────────────────
def get_prompt_for_model(model_name: str, schema_ddl: str,
                         question: str, evidence: str = "",
                         style_override: str = None) -> dict:
    """
    Auto-selects the right prompt builder based on model name.
    style_override forces a specific style regardless of model.

    Returns dict with keys: system (str or None), user (str)
    """
    style = style_override or _detect_style(model_name)

    builders = {
        "qwen3_exact":    lambda: build_qwen3_exact(schema_ddl, question, evidence),
        "qwen3_think":    lambda: build_qwen3_thinking(schema_ddl, question, evidence),
        "qwen3_enriched": lambda: build_qwen3_enriched(schema_ddl, question, evidence),
        "qwen3_fewshot":  lambda: build_qwen3_fewshot(schema_ddl, question, evidence),
        "qwen3_base":     lambda: build_qwen3_base(schema_ddl, question, evidence),
        "omnisql":        lambda: build_omnisql(schema_ddl, question, evidence),
        "arctic_r1":      lambda: build_arctic_r1(schema_ddl, question, evidence),
    }

    if style not in builders:
        raise ValueError(f"Unknown style '{style}'. Choose from: {list(builders.keys())}")

    return builders[style]()


def _detect_style(model_name: str) -> str:
    """Infer the right prompt style from the model name."""
    m = model_name.lower()
    # Arctic-R1 has its own paper-specific prompt format (Appendix C)
    if "arctic" in m:
        return "arctic_r1"
    if "omnisql" in m:
        return "omnisql"
    # User's text-to-SQL finetuned Qwen3 models (trained on stripped DDL,
    # no thinking) — match the user's HF username or text2sql tag, but DO NOT
    # match Arctic-Text2SQL-R1 (handled above) or OmniSQL.
    if "linoril" in m or "qwen3-sql" in m or "text2sql" in m:
        return "qwen3_exact"
    # Generic Qwen3 base model — use rich OmniSQL-style schema + thinking mode
    # (qwen3_base style). This is the right default for un-finetuned Qwen3.
    if "qwen3" in m:
        return "qwen3_base"
    return "omnisql"


AVAILABLE_STYLES = ["qwen3_exact", "qwen3_think", "qwen3_enriched", "qwen3_fewshot", "qwen3_base", "omnisql", "arctic_r1"]
