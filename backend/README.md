# Inkling Backend

> A privacy-preserving local text-to-SQL service.
> Pose a question in plain English; a small open model on your laptop writes the SQL, runs it against your database, and reads back the answer. **Nothing leaves the machine.**

<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/python-3.9+-3776AB?logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white">
  <img alt="Pydantic" src="https://img.shields.io/badge/Pydantic-2.9-E92063?logo=pydantic&logoColor=white">
  <img alt="Ollama" src="https://img.shields.io/badge/Ollama-local-000000">
  <img alt="License" src="https://img.shields.io/badge/license-MIT-22c55e">
</p>

---

> **TL;DR for Windows users.** Open `cmd` or PowerShell in `inkling\backend\` and run `.\run-backend.bat` (venv + deps + uvicorn launch on <http://localhost:8000>). Before the first run, one-shot pull the curated model fleet with `.\pull-models.bat`. See [§8 Quick start](#8-quick-start) for the full walkthrough.
>
> **Diagrams in this README** are written in Mermaid. They render automatically on GitHub. If you are previewing locally and don't see the charts, install a Mermaid-aware viewer (for example VS Code's *Markdown Preview Mermaid Support* extension).

---

## Abstract

We investigate whether a fully-local, consumer-grade text-to-SQL stack can be made competitive with cloud-hosted systems while preserving privacy and zero egress of user data. Inkling is the resulting research artifact: a FastAPI backend that orchestrates open-weight small language models served locally via [Ollama](https://ollama.com), combined with classical inference-time augmentations (few-shot retrieval, self-correction, schema linking, SQL repair, and major-voting), against the [BIRD](https://bird-bench.github.io) benchmark.

We evaluated four open-weight models in the 4B to 8B parameter range. On the `california_schools` slice of BIRD-dev (89 questions), **a 7B reinforcement-learned SQL specialist (Arctic-Text2SQL-R1) reaches 67.42% execution accuracy**, within roughly 1.5 points of its published cloud-served result despite Q8 quantization for consumer GPUs. A notable negative finding: inference-time augmentations that materially improve weaker base models (the author's Qwen3-4B fine-tune climbs from 23.6% greedy to 51.7% with N=8 voting) provide negligible-to-no gains on the RL-trained specialist. The specialist has internalized the techniques the augmentations approximate.

Inkling exposes this entire pipeline behind a typed HTTP and WebSocket API, with two operating modes: an interactive **Usage** mode (streamed chat with regenerate, bookmarks, and training-data export) and an **Evaluation** mode (BIRD benchmark runs with live per-question progress).

---

## Table of Contents

1. [Introduction](#1-introduction)
2. [Research questions and contributions](#2-research-questions-and-contributions)
3. [Methodology](#3-methodology)
4. [Results](#4-results)
5. [System architecture](#5-system-architecture)
6. [API surface](#6-api-surface)
7. [WebSocket event protocol](#7-websocket-event-protocol)
8. [Quick start](#8-quick-start)
9. [Project structure](#9-project-structure)
10. [Frontend](#10-frontend)
11. [Acknowledgements and references](#11-acknowledgements-and-references)
12. [License](#12-license)

---

## 1. Introduction

### 1.1 Text-to-SQL and why local matters

Text-to-SQL is the task of translating a natural-language question into an executable SQL query against a target database. It is a long-running benchmark task at the intersection of NLP and database systems. The current state of the art is dominated by either (a) very large proprietary models (GPT-4 class, roughly 67 to 72% on BIRD-dev) or (b) cloud-hosted fine-tunes of 7B+ specialists.

For domains where data cannot leave the user's machine (clinical records, financial ledgers, legal corpora, internal enterprise data) these cloud-first paths are unusable. **Inkling explores how far a strictly local, consumer-grade stack can go**: a single laptop with 8 GB of VRAM, Ollama for model serving, and SQLite databases.

### 1.2 The BIRD benchmark

[BIRD](https://bird-bench.github.io) (BIg bench for laRge-scale Database grounded text-to-SQL) is the current de-facto benchmark for SQL-grounded reasoning. The dev set provides **1,534 questions** distributed across **11 databases** (`california_schools`, `card_games`, `european_football_2`, and others) with per-question ground-truth SQL, evidence hints, and a `simple / moderate / challenging` difficulty label. Execution accuracy is computed by running both the gold and predicted SQL against the actual SQLite database and comparing result sets.

```
BIRD-dev question distribution by difficulty   (n = 1,534)

simple        ████████████████████████████████████  925  (60.3%)
moderate      ██████████████████                    465  (30.3%)
challenging   █████                                 144  ( 9.4%)
```

### 1.3 Scope

Inkling is **not** a model: it is the surrounding research apparatus. It provides:

- Reproducible benchmark harness with per-question streaming progress
- Interactive workspace for ad-hoc text-to-SQL chat
- Schema preprocessing for user-uploaded SQLite databases
- A general-vs-SQL classifier so an SQL-tuned model is not asked to handle "hi"
- Training-data export in four canonical formats for downstream SFT

---

## 2. Research questions and contributions

We posed four concrete questions:

| # | Question | Found |
|---|---|---|
| RQ1 | Can a fully-local 7B model approach cloud-served accuracy on BIRD-dev? | **Yes**, within roughly 1.5 points of the published Arctic-R1 number, with Q8 quantization on a single 8 GB GPU. |
| RQ2 | Do classical inference-time augmentations (self-correct, few-shot, schema-link, SQL-repair, major-voting) help small RL-trained specialists? | **Mostly no.** Marginal-to-zero gains on Arctic-R1; meaningful gains on weaker base models. |
| RQ3 | Can a single chat surface serve both general conversation *and* SQL questions without an SQL specialist always emitting SQL for "hi"? | **Yes.** A lightweight heuristic-plus-LLM classifier routes inputs at sub-second latency. |
| RQ4 | Can user-uploaded ad-hoc SQLite databases reach BIRD-comparable schema-prompt quality without manual curation? | **Mostly yes.** Automated example-value sampling plus foreign-key inference recovers the bulk of BIRD's curated metadata for prompt construction. |

**Contributions of this repository**

1. A complete, audited FastAPI backend implementing all five canonical inference-time augmentations.
2. End-to-end streaming chat over WebSocket with stage-by-stage progress events.
3. A free-tier preprocessing pipeline for arbitrary uploaded SQLite files (example values plus FK inference; LLM-described "quality tier" is left as an opt-in).
4. A safe-mode SQL gate (read-only execution plus destructive-operation refusal).
5. Native training-data export in four formats (ChatML, Alpaca, BIRD, raw).
6. A typed router and service layer so the research and product paths share one source of truth.

---

## 3. Methodology

### 3.1 Models evaluated

All models served via [Ollama](https://ollama.com); quantization stated as packaged.

| Model | Params | Quant | Pull command | Role |
|---|---|---|---|---|
| **Arctic-Text2SQL-R1-7B** | 7B | Q8 GGUF | `ollama pull a-kore/Arctic-Text2SQL-R1-7B` | SQL specialist (RL-trained on Spider/BIRD-like) |
| **OmniSQL-7B** | 7B | Q4_K_M | `ollama pull hf.co/mradermacher/OmniSQL-7B-GGUF:Q4_K_M` | SQL specialist (SFT-trained) |
| **Qwen3-8B** | 8B | Q4_K_M (Ollama default) | `ollama pull qwen3:8b` | General base + thinking mode |
| **Qwen3-4B fine-tune** | 4B | Q4_K_M | `ollama pull hf.co/lINoRIl/qwen3-4B-text2sql-gguf-q4km` | Author's custom BIRD-trained fine-tune |
| Qwen3-1.7B fine-tune | 1.7B | Q4 GGUF | `ollama pull hf.co/lINoRIl/qwen3-1.7B-text2sql-gguf` | Small fine-tune (speed reference) |
| `nomic-embed-text` | n/a | n/a | `ollama pull nomic-embed-text` | Few-shot retrieval embeddings |

### 3.2 Prompt styles

Seven prompt families live in `prompt_styles.py`, auto-detected per model:

- `omnisql`: exact prompt from the OmniSQL paper (rich schema with example values plus CoT)
- `arctic_r1`: Appendix C prompt from the Arctic-Text2SQL-R1 paper
- `qwen3_exact`: author's Qwen3-fine-tune training format (stripped schema, no thinking)
- `qwen3_base`: rich schema plus thinking mode; the default fallback for any unknown model
- `qwen3_think`: explicit thinking enabled with SQL-expert system
- `qwen3_enriched`: adds extra FK relationship hints
- `qwen3_fewshot`: Qwen3 with 2 in-context examples preceding the question

Unknown models gracefully fall back to **`qwen3_base`** via `pipeline.safe_style_for`, so dropping in any Ollama instruction-tuned model just works.

### 3.3 Internal model assignments

The Setup screen exposes one model picker (the **chat model**), but a single turn actually orchestrates several internal LLM calls. The table below documents every role and which model fills it, so an operator knows what *must* be installed and what is not user-configurable.

| Role | When | Model used | Where to change |
|---|---|---|---|
| **Question classifier** (general vs SQL) | Every chat turn (unless the heuristic short-circuits) | `qwen3:8b` (hardcoded) | `api/services/classifier_service.py` |
| **General-chat replier** | When the classifier returns `general` | The user-selected chat model | Setup screen |
| **SQL generator** | When the classifier returns `sql` | The user-selected chat model | Setup screen |
| **Summarizer** (writes the final natural-language answer) | After SQL execution succeeds | `qwen3:8b` if the chat model is SQL-tuned (`arctic` / `omnisql` / `text2sql` / `qwen3-sql` in its id); otherwise the chat model itself | `api/services/summarize_service.py` (`_pick_summary_model`) |
| **Error explainer** (translates SQLite errors to plain English) | After SQL execution fails | Same auto-routing as the summarizer | `api/services/summarize_service.py` |
| **Schema-link filter** (optional augmentation) | Only if `schema_link_model` toggle is on | User-selectable per request | Augmentation panel |
| **Few-shot embedder** | Only if `few_shot_k > 0` (and once at cache-build time) | `nomic-embed-text:latest` (hardcoded) | `few_shot.py` |

**Why summaries auto-route to `qwen3:8b`.** SQL-tuned specialists (Arctic-R1, OmniSQL-7B, the Qwen3-4B fine-tune) are excellent at writing SQL but their prose-generation distribution is narrow. Asking them to produce a chatty natural-language answer often yields stilted or malformed output. The router silently swaps to `qwen3:8b` for the summarizer so the user sees a fluent answer regardless of the chat model. If the chat model is a general LM (e.g. `qwen3:8b` itself), no swap happens.

**Practical consequence.** `qwen3:8b` is required not just for greetings; it is the silent partner behind every SQL turn's natural-language answer when a specialist is selected. `pull-models.bat` ([§8.4](#84-pull-at-least-one-model)) installs it first.

### 3.4 Inference-time augmentations

Five toggles, all default off. Cost is amortized over typical small-DB evaluation:

| Toggle | What it does | Marginal cost |
|---|---|---|
| `sql_repair` | Regex-based post-process: missing backticks, wrong-table refs | ~0 ms |
| `self_correct` | Retry once with the SQLite error in context if execution fails | +1 LLM call on failure only |
| `few_shot_k` | Inject top-`k` (question, SQL) pairs from BIRD-train via cosine over `nomic-embed-text` | +~1 s per query |
| `schema_link_model` | A fast LLM pass narrows the schema before generation | +1 LLM call |
| `n_samples` | Generate `n` candidates at T=1.0, return majority vote on result-set match | +n× generation time |

### 3.5 Evaluation protocol

For each (model, augmentation) combination:

1. Load the filtered BIRD-dev split (optionally per-difficulty).
2. For each question:
   - Build the schema (style-aware: OmniSQL-rich for BIRD; preprocessed metadata for user DBs).
   - Build the prompt (style-aware per model).
   - Apply augmentations if enabled.
   - Execute predicted SQL against the live SQLite database.
   - Execute gold SQL.
   - Compare result sets via `sql_utils.results_match` (set-based, case-aware).
3. Persist per-question results and the run summary to `results/<run>.json` (interoperable with the standalone CLI `evaluate.py`).
4. Stream `progress` events over WebSocket `/ws/eval/{run_id}` for live UI feedback.

---

## 4. Results

> **Evaluation scope.** Headline numbers below are measured on the `california_schools` slice of BIRD-dev (**N = 89 questions**: 54 simple, 30 moderate, 5 challenging). This is the slice on which we ran the comparable cross-model sweep; it preserves BIRD's difficulty distribution and was sufficient to establish the ranking.

### 4.1 Headline accuracy comparison

```mermaid
---
config:
  xyChart:
    width: 1100
    height: 460
    chartOrientation: horizontal
    plotReservedSpacePercent: 72
    titleFontSize: 22
    titlePadding: 22
  themeVariables:
    xyChart:
      backgroundColor: "#0e1117"
      titleColor: "#e7e6dd"
      xAxisLabelColor: "#c1c0b6"
      xAxisTitleColor: "#87867c"
      xAxisLineColor: "#3a3a35"
      xAxisTickColor: "#3a3a35"
      yAxisLabelColor: "#e7e6dd"
      yAxisTitleColor: "#87867c"
      yAxisLineColor: "#3a3a35"
      yAxisTickColor: "#3a3a35"
      plotColorPalette: "#58574e, #87867c, #c69c4a, #e74c3c"
---
xychart-beta horizontal
    title "BIRD · california_schools · execution accuracy (n = 89)"
    x-axis ["Qwen3-8B   base", "Qwen3-4B   fine-tune, n=8", "OmniSQL-7B   greedy", "Arctic-R1-7B   greedy"]
    y-axis "accuracy %" 0 --> 80
    bar [40.45, 0, 0, 0]
    bar [0, 51.69, 0, 0]
    bar [0, 0, 57.30, 0]
    bar [0, 0, 0, 67.42]
```

| Model | Params | Quant | Prompt style | Config | Accuracy |
|---|---:|---|---|---|---:|
| Qwen3-8B base (thinking) | 8B | Q4_K_M | `qwen3_base` (auto) | greedy, n=1 | 40.45% |
| Qwen3-4B fine-tune | 4B | Q4_K_M | `qwen3_base` (override) | major-vote, n=8, T=1.0 | 51.69% |
| OmniSQL-7B | 7B | Q4_K_M | `omnisql` (auto) | greedy, n=1 | 57.30% |
| **Arctic-Text2SQL-R1-7B** | **7B** | **Q8** | **`omnisql` (override)** | **greedy, n=1** | **67.42%** |

The headline finding: a single open-weight 7B model, Q8-quantized and running on consumer hardware via Ollama, lands within roughly 1.5 points of its cloud-served paper accuracy (Arctic-R1 paper: 68.9%; ours: 67.42%). The remaining gap is consistent with Q8 quantization error on logit-sensitive RL-trained models.

> **Reproducibility note on prompt style.** Two rows above use an explicit `style_override`. The system's auto-routing picks `arctic_r1` for the Arctic model and `qwen3_exact` for the Qwen3-4B fine-tune (matching each paper's published template), but the OmniSQL-rich schema renderer outperformed both on this slice. To reproduce the headline 67.42% from a fresh install, pass `"style_override": "omnisql"` to `/api/chat` (or pick **Prompt: omnisql** in the frontend Setup screen). With the auto-detected `arctic_r1` style at the same `n=1` baseline, the Arctic model lands around 65%.

### 4.2 Inference-time augmentations: a negative result

We swept the five inference-time augmentations (`sql_repair`, `self_correct`, `few_shot_k`, `schema_link`, `n_samples`) across the four models. The qualitative shape of the result is more informative than per-cell numbers:

| Augmentation | Effect on **base** Qwen3:8b | Effect on **fine-tune** Qwen3-4B | Effect on **specialist** Arctic-R1 |
|---|---|---|---|
| `sql_repair` | small positive | small positive | roughly 0 to slight negative |
| `self_correct` | small positive | small positive | roughly 0 (rare execution failures) |
| `few_shot_k=3` | small-to-moderate positive | small positive | slight negative |
| `schema_link` | mixed | mixed | slight negative |
| `n_samples=8` (major-vote, T=1.0) | moderate positive | **largest single gain** | small negative |

**Interpretation.** Classical inference-time augmentations remain valuable for weaker base models. For the Qwen3-4B fine-tune the combination of a richer prompt template plus n=8 majority voting at T=1.0 more than doubles accuracy (23.6% with the training-format `qwen3_exact` prompt at greedy n=1, to 51.7% with `qwen3_base` + n=8). For an RL-trained SQL specialist, the same techniques are at best decorative and occasionally harmful: the model has already internalized the behaviour the augmentations approximate.

This motivates the default UI choice: augmentations live behind an *opt-in* `▾ advanced options` panel, never on by default.

### 4.3 Determinism caveat

Generation on quantized GGUF models is **not perfectly deterministic at T=0** on GPUs that batch operations. The same prompt repeated three times can produce three different (still valid) SQL queries. Eval runs accept this as inherent measurement noise; per-difficulty bands typically swing by no more than 1 pp run-to-run on the n=89 sample.

---

## 5. System architecture

### 5.1 Component diagram

```mermaid
---
config:
  theme: base
  flowchart:
    curve: basis
    nodeSpacing: 55
    rankSpacing: 90
    htmlLabels: true
  themeVariables:
    fontFamily: "Inter, system-ui, sans-serif"
    fontSize: "14px"
    background: "#0e1117"
    primaryColor: "#1a1f2a"
    primaryBorderColor: "#e74c3c"
    primaryTextColor: "#e7e6dd"
    lineColor: "#87867c"
    edgeLabelBackground: "#0e1117"
    clusterBkg: "#161b22"
    clusterBorder: "#3a3a35"
    titleColor: "#e7e6dd"
---
flowchart LR
    User(("User<br/>browser"))

    subgraph FE["FRONTEND · localhost:5173"]
        direction TB
        Routes["Routes<br/>Landing · Setup · Chat · Eval"]
        Client["lib/api.ts<br/>typed axios + WebSocket"]
        Routes --> Client
    end

    subgraph BE["BACKEND · FastAPI · localhost:8000"]
        direction TB
        Routers["Typed routers<br/>chat · eval · sessions · databases<br/>prompts · bookmarks · meta"]
        Services["Service layer<br/>classifier · pipeline · summarize<br/>preprocess · upload · session"]
        Routers --> Services
    end

    Meta[("SQLite metadata.db<br/>sessions · messages<br/>bookmarks · eval runs")]
    Ollama[("Ollama runtime · :11434<br/>Arctic · Qwen3 · OmniSQL<br/>nomic-embed-text")]
    DBs[("SQLite databases<br/>BIRD-dev + user uploads<br/>read-only mode")]

    User -->|HTTP| Routes
    Client -->|"HTTP /api/*"| Routers
    Client -->|"WS /ws/chat<br/>WS /ws/eval/:run_id"| Routers
    Services --> Meta
    Services --> Ollama
    Services --> DBs

    classDef brandNode fill:#1a1f2a,stroke:#e74c3c,stroke-width:2.5px,color:#e7e6dd
    classDef storeNode fill:#0e1117,stroke:#58574e,stroke-width:1.5px,color:#c1c0b6
    classDef runtimeNode fill:#0e1117,stroke:#c69c4a,stroke-width:1.8px,color:#c1c0b6
    classDef userNode fill:#0e1117,stroke:#87867c,stroke-width:1.5px,color:#e7e6dd

    class User userNode
    class Routes,Client,Routers,Services brandNode
    class Meta,DBs storeNode
    class Ollama runtimeNode
```

### 5.2 Chat pipeline (`POST /api/chat` and `WS /ws/chat`)

```mermaid
flowchart TB
    Q[User question + session config]
    Q --> Cls{Classifier<br/>heuristic short-circuit<br/>+ qwen3:8b fallback}
    Cls -->|general chat| Gen[General Chat<br/>qwen3:8b · always]
    Cls -->|database question| SL[Schema Linking<br/>optional]
    SL --> Pr[Prompt Builder<br/>style-aware per model]
    FS[Few-Shot Retriever<br/>nomic-embed-text + BIRD-train] -.optional.-> Pr
    Pr --> Genr[SQL Generator<br/>n samples at T]
    Genr -->|n samples| MV[Major-Vote<br/>on result-set match]
    Genr -->|single sample| One[Greedy pick]
    MV --> SC{Self-Correct?<br/>optional}
    One --> SC
    SC -->|exec fails · retry| Genr
    SC -->|ok| Rep[SQL Repair<br/>optional]
    Rep --> Safety{Safe-Mode Gate<br/>destructive ops?}
    Safety -->|block| Blk[Refusal + reason]
    Safety -->|allow| Exec[(Execute on SQLite<br/>read-only, row cap)]
    Exec -->|error| ErrLLM[Error Explainer<br/>LLM call]
    Exec -->|rows| Sum[Summarizer LLM<br/>token stream]
    Sum --> Out[ChatResponse]
    Gen --> Out
    ErrLLM --> Out
    Blk --> Out
```

Every arrow in this diagram emits a typed event over the WebSocket so the UI can render stage-by-stage progress (see [§7](#7-websocket-event-protocol)).

### 5.3 Evaluation pipeline (`POST /api/eval/runs` and `WS /ws/eval/{run_id}`)

```mermaid
flowchart LR
    Cfg["Run config<br/>(model · db · limit · difficulty · augs)"]
    Cfg --> Q[Load BIRD-dev questions<br/>filtered + capped]
    Q --> Loop{For each question}
    Loop --> Pred[Chat pipeline<br/>without summarization]
    Pred --> Gold[(Execute gold SQL)]
    Pred --> Cmp[results_match]
    Gold --> Cmp
    Cmp --> Acc[Update running accuracy<br/>per difficulty]
    Acc --> Save[(Persist row to<br/>eval_runs · results/*.json)]
    Save --> WS[Emit progress event<br/>WS /ws/eval/run_id]
    WS --> Loop
    Loop -->|done| Final[Final run JSON<br/>+ difficulty breakdown<br/>+ avg time + errors]
```

Eval runs are **asynchronous**: `POST /api/eval/runs` returns immediately with a `run_id`; an asyncio task drives the loop and pushes events. The per-question CPU-bound work is run in `asyncio.to_thread` to keep the event loop free for the WebSocket fan-out.

### 5.4 Layered service architecture

```
api/
├── routers/         HTTP & WebSocket endpoints (thin, no logic)
├── schemas/         Pydantic v2 request/response models
├── services/        Business logic (orchestrate the research core)
│   ├── pipeline.py        : shared helpers (db_path_for, get_schema, call_ollama)
│   ├── chat_service.py    : answer_question + regenerate
│   ├── eval_service.py    : async run loop
│   ├── classifier_service : general-vs-SQL routing
│   ├── preprocess_service : example-value + FK inference for user DBs
│   ├── summarize_service  : natural-language summarizer + error explainer
│   ├── database_service   : schema introspection
│   ├── upload_service     : SQLite validation + safe storage
│   ├── llm_service        : Ollama model listing
│   ├── session_service    : session CRUD over metadata.db
│   ├── prompt_service     : builtin + custom prompt CRUD
│   └── bookmark_service   : bookmarks CRUD
└── storage/
    └── metadata.py        : single SQLite metadata store with lightweight migrations
```

### 5.5 Schema preprocessing for user-uploaded SQLite

Uploaded databases miss BIRD's curated metadata (rich column descriptions, example values, declared foreign keys). On upload, `preprocess_service` runs synchronously inside the upload route to recover a portion of this for prompt quality:

```mermaid
flowchart LR
    Up[Upload .sqlite/.db<br/>under 200 MB]
    Up --> Val[Magic-byte + size validation]
    Val --> Save[(api/storage/user_databases/)]
    Save --> Pre[Preprocess]
    Pre --> Sample["Per column<br/>SELECT DISTINCT col LIMIT 5"]
    Pre --> Pragma["PRAGMA table_info<br/>+ foreign_key_list"]
    Pre --> Infer[FK inference<br/>via column-name matching to PKs]
    Sample --> Meta["Write metadata JSON<br/>api/storage/preprocessed/{db}.json"]
    Pragma --> Meta
    Infer --> Meta
    Meta --> Ready[Available for chat + eval]
```

`pipeline.get_schema` detects user-DB paths and routes to `preprocess_service.build_user_schema_prompt`, which assembles a CREATE-TABLE-style schema with example values and inferred-vs-declared FKs flagged.

### 5.6 Safety

- All SQL execution opens SQLite with `mode=ro` (URI form), so the DB file cannot be modified.
- A `BEGIN TRANSACTION; ... ROLLBACK` envelope wraps every query, defending against rogue write attempts.
- A regex gate refuses `DROP / DELETE / UPDATE / ALTER / TRUNCATE / INSERT / REPLACE / CREATE / GRANT / REVOKE` unless `safe_mode=false` is explicitly passed.
- Row results are capped at `MAX_RESULT_ROWS` (default 1,000) with a `result_truncated` flag in the response.

---

## 6. API surface

Full interactive specification at `http://localhost:8000/docs` once running. Summary:

### Meta
| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | Liveness check |
| `GET` | `/api/info` | Server metadata + feature flags |

### Models (Ollama-backed)
| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/models` | List installed Ollama models with auto-detected prompt style |
| `GET` | `/api/models/{model_id:path}` | Single-model detail + raw Ollama `/api/show` payload |

### Databases
| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/databases` | List BIRD + uploaded databases |
| `GET` | `/api/databases/{id}` | Detail (tables list, size, type) |
| `GET` | `/api/databases/{id}/schema` | Structured schema (PK, FK, columns, types) |
| `GET` | `/api/databases/{id}/tables/{table}/preview?limit=N` | Row preview |
| `POST` | `/api/databases/upload` | Multipart upload (auto-validates + preprocesses) |
| `POST` | `/api/databases/{id}/preprocess` | Re-run preprocessing on a user-uploaded DB |
| `DELETE` | `/api/databases/{id}` | Delete a user-uploaded DB (BIRD built-ins protected) |

### Prompts
| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/prompts` | List builtin + custom prompts |
| `GET` | `/api/prompts/{id:path}` | Single prompt |
| `POST` | `/api/prompts` | Create custom prompt |
| `PUT` | `/api/prompts/{id}` | Update (builtins refused) |
| `DELETE` | `/api/prompts/{id}` | Delete (builtins refused) |

### Sessions
| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/sessions` | Create a workspace |
| `GET` | `/api/sessions` | List sessions, most-recent first |
| `GET` | `/api/sessions/{id}` | Session with full message history |
| `PUT` | `/api/sessions/{id}` | Update session metadata |
| `DELETE` | `/api/sessions/{id}` | Delete session (cascade messages) |
| `GET` | `/api/sessions/{id}/export?format=...` | **Export training data** (ChatML / Alpaca / BIRD / raw JSONL) |

### Chat
| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/chat` | Synchronous chat |
| `POST` | `/api/chat/regenerate/{message_id}` | Re-run a saved chat turn |
| `WS` | `/ws/chat` | **Streamed chat** with per-stage events |

### Bookmarks
| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/bookmarks?session_id=...&message_id=...` | List bookmarks |
| `GET` | `/api/bookmarks/{id}` | Single bookmark |
| `POST` | `/api/bookmarks` | Save a bookmark (message or session) |
| `DELETE` | `/api/bookmarks/{id}` | Remove bookmark |

### Evaluation
| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/eval/runs` | Start a benchmark run (async) |
| `GET` | `/api/eval/runs` | List runs |
| `GET` | `/api/eval/runs/{id}` | Full detail + per-question results when complete |
| `GET` | `/api/eval/runs/{id}/status` | Lightweight polling payload |
| `DELETE` | `/api/eval/runs/{id}` | Cancel + delete row |
| `GET` | `/api/eval/preview?db_id=...&difficulty_filter=...` | Question-count preview for a DB |
| `WS` | `/ws/eval/{run_id}` | Live per-question progress stream |

---

## 7. WebSocket event protocol

Both `/ws/chat` and `/ws/eval/{run_id}` use a uniform `{type, ...payload}` envelope. The chat stream looks like:

| Order | Event `type` | Payload | Meaning |
|---|---|---|---|
| 1 | `stage` | `{stage: "classifying"}` | Router is deciding general vs SQL |
| 2 | `mode_chosen` | `{mode: "sql"\|"general"}` | Classifier decision |
| 3a | `stage` | `{stage: "schema_linking"}` | Optional augmentation |
| 3 | `stage` | `{stage: "generating", n_samples}` | LLM is writing SQL |
| 4 | `sql_ready` | `{sql_generated, sql_executed}` | Final SQL ready (post-repair) |
| 5 | `stage` | `{stage: "executing"}` | Hitting SQLite |
| 6 | `rows_ready` | `{columns, rows, row_count, truncated}` | Result set |
| 7 | `stage` | `{stage: "summarizing"}` | Natural-language summarizer starts |
| 8 | `summary_token`* | `{text}` | Streaming tokens (repeated) |
| 9 | `done` | `{response: ChatResponse}` | Terminal: full response payload |

Error-path terminals:

- `error_result`: SQL ran but failed (carries `error_explanation` from a second LLM call)
- `blocked`: safe-mode refused destructive SQL
- `error`: connection-level failure (`code` field for typed routing)

Eval-stream events: `progress` (per-question), `complete`, `cancelled`, `failed`, `heartbeat` (every 30 s of idle).

---

## 8. Quick start

### 8.1 Prerequisites

- **Python 3.9+** (tested on Python 3.9 / Windows 11)
- **[Ollama](https://ollama.com/download)** installed and running on the default port `11434`
- **(Optional, only needed for Evaluation mode) BIRD-dev dataset.** See [§8.5](#85-bird-dev-dataset-for-evaluation-mode) below.

### 8.2 The one-liner: Windows batch launcher

If you are on Windows, the easiest path is the included batch file. From a `cmd` or PowerShell prompt **inside `inkling\backend\`**:

```powershell
.\run-backend.bat
```

The script does the following:

1. Creates the virtualenv at `backend\venv\` if it does not already exist.
2. Installs or updates dependencies from `requirements.txt`.
3. Probes Ollama and warns if it is not reachable.
4. Starts uvicorn on `http://localhost:8000` with `--reload`.

Re-running the script when everything is already set up is fast. The pip step is a near-no-op when nothing has changed.

### 8.3 Manual setup (any OS)

If you would rather not use the batch file, or you are on macOS or Linux:

```powershell
# from inkling\backend\, one-time setup:
python -m venv venv
.\venv\Scripts\python -m pip install -U pip
.\venv\Scripts\pip install -r requirements.txt

# then to run:
.\venv\Scripts\python -m uvicorn api.main:app --reload --port 8000
```

Verify it is up:

```powershell
curl http://localhost:8000/health
# {"status":"ok","version":"0.1.0"}
```

Interactive API docs: <http://localhost:8000/docs>

### 8.4 Pull at least one model

The classifier and the fallback prompt both use `qwen3:8b`, so that is the only *strictly* required model.

**Easiest path on Windows** (pulls the full curated fleet, plus the few-shot embedder, in one shot):

```powershell
.\pull-models.bat
```

The script is idempotent; re-running it only transfers what is missing. Total footprint is roughly 19 GB on disk.

**Manual equivalent:**

```powershell
ollama pull qwen3:8b
ollama pull nomic-embed-text
ollama pull a-kore/Arctic-Text2SQL-R1-7B
ollama pull hf.co/mradermacher/OmniSQL-7B-GGUF:Q4_K_M
ollama pull hf.co/lINoRIl/qwen3-4B-text2sql-gguf-q4km
```

Any other instruction-tuned Ollama model will also work; it will be served the `qwen3_base` fallback prompt (see [§3.2](#32-prompt-styles)).

### 8.5 BIRD-dev dataset (for Evaluation mode)

BIRD-dev is required only for the **Evaluation** workspace. Chat works fine without it (against built-in BIRD DBs you have pre-downloaded, or against your own uploaded SQLite files).

**Download** the official release from <https://bird-bench.github.io>. You will get two artifacts:

- `dev.json`: the question list (about 1,534 questions across 11 databases)
- `dev_databases/`: one subfolder per database, each containing a `.sqlite` file

**Tell the backend where they live.** Copy the env template and edit it:

```powershell
copy .env.example .env
# then open .env in any editor and set the two paths
```

`.env` contents:

```
INKLING_BIRD_DEV_JSON=C:\path\to\bird\dev\dev.json
INKLING_BIRD_DB_ROOT=C:\path\to\bird\dev\dev_databases
```

The `.env` file is gitignored, so your local filesystem paths never get committed. If you don't create a `.env`, the backend looks under `backend/data/bird/dev/` by default, so you can drop BIRD there if you prefer the zero-config route.

> **Note on size and licensing.** BIRD-dev with all 11 SQLite databases is several gigabytes and ships under the CC-BY-SA-4.0 license; it is intentionally NOT bundled in this repository. Always download it from the official source.

### 8.6 Run the test suites (optional)

Each phase has its own test entry-point at the backend root:

```powershell
# Research-code unit tests (fast, no Ollama)
.\venv\Scripts\python test_extraction.py
.\venv\Scripts\python test_self_correction.py
.\venv\Scripts\python test_sql_repair.py
.\venv\Scripts\python test_schema_linking.py

# API end-to-end (backend must be running, Ollama needed for chat tests)
.\venv\Scripts\python test_api.py

# Skip slow LLM-touching tests:
$env:SKIP_SLOW="1"; .\venv\Scripts\python test_api.py

# Configuration audit (confirms all four models route to correct styles)
.\venv\Scripts\python audit_setup.py
```

### 8.7 First request

```powershell
# Start a session
curl -X POST http://localhost:8000/api/sessions `
  -H "Content-Type: application/json" `
  -d '{ "model_id":"qwen3:8b", "database_id":"california_schools" }'

# Use the returned id for chat
curl -X POST http://localhost:8000/api/chat `
  -H "Content-Type: application/json" `
  -d '{
    "question": "How many schools have an SAT reading average above 600?",
    "model_id": "qwen3:8b",
    "database_id": "california_schools"
  }'
```

For streaming, connect a WebSocket client to `ws://localhost:8000/ws/chat` and send the same JSON as the first message.

### 8.8 Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `WinError 10013` on startup | Previous uvicorn still holding port 8000 | `Get-NetTCPConnection -LocalPort 8000 \| % { Stop-Process $_.OwningProcess -Force }` |
| `Ollama not reachable` | Ollama daemon not started | Start Ollama (tray app on Win/Mac, or `ollama serve`) |
| `Database X is a reserved BIRD id` | Uploaded file's sanitized name collides with a BIRD DB | Rename the file before upload |
| Slow first generation | Ollama is loading model into VRAM | Warm-up takes 5 to 20 s; subsequent calls are fast |
| `FileNotFoundError` on `dev.json` | BIRD path in `.env` is wrong or unset | Re-check `INKLING_BIRD_DEV_JSON` in `.env`; chat works without it but eval does not |
| `Unknown style 'X'` | Selected an unrecognised model | Should not happen post-`safe_style_for`; falls back to `qwen3_base` |
| Diagrams in this README don't render in my editor | The README uses Mermaid; many local viewers don't support it | They render natively on GitHub. For local preview install a Mermaid-aware viewer (VS Code's *Markdown Preview Mermaid Support* extension works well) |

---

## 9. Project structure

```
backend/
├── venv/                       # virtualenv (gitignored, created by run-backend.bat)
├── api/                        # FastAPI application
│   ├── main.py                   # app factory, CORS, router mounting
│   ├── config.py                 # paths, URLs, defaults (single source of truth)
│   ├── routers/                  # HTTP endpoints (one file per feature)
│   │   ├── meta.py · models.py · databases.py · chat.py
│   │   ├── sessions.py · prompts.py · bookmarks.py · eval.py
│   ├── schemas/                  # Pydantic request/response models
│   ├── services/                 # Business logic (12 modules)
│   └── storage/                  # SQLite metadata.db + user_databases/ + preprocessed/
│
├── (research core: kept intact, imported by api/services)
│   ├── prompt_styles.py          # 7 prompt style families + _detect_style
│   ├── schema_utils.py           # rich BIRD schema rendering, DDL fallback
│   ├── sql_utils.py              # extraction, execution, major_vote, results_match
│   ├── self_correction.py        # generate-then-retry-on-error
│   ├── sql_repair.py             # regex post-processor for common SQL mistakes
│   ├── schema_linking.py         # LLM column-filter
│   └── few_shot.py               # nomic embeddings over BIRD-train
│
├── evaluate.py                   # CLI evaluation runner (still works standalone)
├── compare.py · summarize.py     # offline analysis scripts
├── test_*.py                     # unit tests (research code) + test_api.py (e2e)
├── audit_setup.py                # config sanity check (model to style mapping)
├── run-backend.bat               # Windows one-shot setup + launch script
├── pull-models.bat               # Windows one-shot Ollama model puller
├── few_shot_cache/               # BIRD train embeddings (gitignored)
├── results/                      # eval JSON outputs (shared between CLI and API)
├── data/                         # (optional) BIRD-dev lives here by default (gitignored)
├── .env.example                  # copy to .env to override BIRD paths etc.
├── .env                          # local overrides (gitignored)
├── .gitignore
├── requirements.txt
└── README.md                     # this file
```

---

## 10. Frontend

Inkling ships with a matching React + Vite + TypeScript frontend implementing the four user surfaces:

- **Landing**: hero with animated schema diagram.
- **Setup**: three-step workspace configuration (model · database · finalize), with featured cards, upload zone, advanced augmentation toggles, and continue-a-workspace resume.
- **Chat**: full WebSocket-streamed workspace with collapsible per-turn sections (Generated SQL / Query Result / Answer), regenerate, bookmarks, schema preview, CSV export per result, and training-data export.
- **Evaluation**: launch panel with augmentation toggles, live runs list, per-question expandable detail rows, difficulty breakdown, and CSV export.

The frontend is a sibling folder in this monorepo at `inkling/frontend/`. It targets this backend at `http://localhost:8000` by default via the Vite dev-server proxy (override with `VITE_BACKEND_URL` in `frontend/.env`).

```powershell
# from inkling/frontend/
.\run-frontend.bat
# or, manually:
npm install
npm run dev
# open http://localhost:5173
```

See `frontend/README.md` for the full UI walkthrough, design tokens, and information architecture.

---

## 11. Acknowledgements and references

This project builds on prior research and open-weight model releases. Key references:

- **BIRD benchmark.** Li, Hui et al. *"Can LLM Already Serve as A Database Interface? A BIg bench for laRge-scale Database grounded text-to-SQL"*. NeurIPS 2023. [bird-bench.github.io](https://bird-bench.github.io)
- **OmniSQL.** Li et al. *"OmniSQL: Synthesizing High-quality Text-to-SQL Data at Scale"*. 2025. Prompt template used in `prompt_styles.omnisql`.
- **Arctic-Text2SQL-R1.** Snowflake. RL-trained 7B text-to-SQL specialist. Prompt template per Appendix C; weights via the [Arctic-Text2SQL-R1 release](https://huggingface.co/Snowflake/Arctic-Text2SQL-R1-7B).
- **Qwen3.** Alibaba. [Qwen3 release](https://huggingface.co/Qwen). Used both as the general chat model (qwen3:8b) and as the base for an author-trained text-to-SQL fine-tune.
- **Ollama.** [ollama.com](https://ollama.com). Local model serving runtime.
- **FastAPI.** [fastapi.tiangolo.com](https://fastapi.tiangolo.com). The backend framework.

---

## 12. License

This repository is released under the MIT License. See `LICENSE` for details.

The BIRD benchmark, prompt templates from OmniSQL and Arctic-R1, and the model weights retain their respective upstream licenses; please consult each source for use restrictions.

---

<p align="center">
  <i>Inkling: text-to-SQL, on your machine.</i>
</p>
