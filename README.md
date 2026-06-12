# Inkling

> Ask a database a question in plain English. A small open model on your laptop writes the SQL, runs it, and reads back the answer. **Nothing leaves the machine.**

<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/python-3.9+-3776AB?logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white">
  <img alt="React" src="https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=white">
  <img alt="TypeScript" src="https://img.shields.io/badge/TypeScript-6-3178C6?logo=typescript&logoColor=white">
  <img alt="Tailwind" src="https://img.shields.io/badge/Tailwind-4-06B6D4?logo=tailwindcss&logoColor=white">
  <img alt="Ollama" src="https://img.shields.io/badge/Ollama-local-000000">
  <img alt="License" src="https://img.shields.io/badge/license-MIT-22c55e">
</p>

<p align="center">
  <img src="showcase/1.jpg" alt="Inkling — chat workspace" width="900">
</p>

---

## What is this?

Inkling is a **privacy-preserving text-to-SQL workspace** that runs entirely on consumer hardware. It orchestrates open-weight small language models (4B–8B parameters) served locally via [Ollama](https://ollama.com), with inference-time augmentations (few-shot retrieval, self-correction, schema linking, SQL repair, and majority voting), evaluated against the [BIRD](https://bird-bench.github.io) benchmark.

### Two operating modes

- **Chat** — conversational workspace with streamed SQL generation, result tables, natural-language answers, bookmarks, and training-data export.
- **Evaluation** — benchmark launcher against BIRD-dev with live per-question progress, difficulty breakdowns, and CSV export.

### Key result

A 7B RL-trained SQL specialist (Arctic-Text2SQL-R1) reaches **67.42% execution accuracy** on the BIRD `california_schools` slice, within ~1.5 points of its cloud-served paper result — all running locally on a single GPU.

---

## Screenshots

<p align="center">
  <img src="showcase/2.jpg" alt="Inkling — evaluation workspace" width="900">
</p>
<p align="center">
  <img src="showcase/3.jpg" alt="Inkling — setup screen" width="900">
</p>

---

## Quick Start

### Prerequisites

| Requirement | Version |
|---|---|
| **Python** | 3.9+ |
| **Node.js** | 18+ |
| **[Ollama](https://ollama.com/download)** | Latest, running on default port |

### 1 · Pull models (~19 GB one-time download)

```powershell
cd backend
.\pull-models.bat
```

### 2 · Start the backend

```powershell
cd backend
.\run-backend.bat
# → http://localhost:8000
# → API docs at http://localhost:8000/docs
```

### 3 · Start the frontend

```powershell
cd frontend
.\run-frontend.bat
# → http://localhost:5173
```

Open [http://localhost:5173](http://localhost:5173) and start a session.

### Manual setup (any OS)

```bash
# Backend
cd backend
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
python -m uvicorn api.main:app --reload --port 8000

# Frontend (in a separate terminal)
cd frontend
npm install
npm run dev
```

---

## Architecture

```
┌──────────────────────────────────────────────────────┐
│  Browser · localhost:5173                             │
│  React 19 · TypeScript · Tailwind 4 · Vite           │
│  Pages: Landing · Setup · Chat · Eval                │
└────────────────┬──────────────┬───────────────────────┘
                 │ HTTP /api/*  │ WS /ws/chat
                 │              │ WS /ws/eval/:id
┌────────────────▼──────────────▼───────────────────────┐
│  FastAPI · localhost:8000                              │
│  Routers → Services → Storage                         │
│  8 routers · 12 service modules · Pydantic v2 schemas │
├───────────────────────────────────────────────────────┤
│  Research Core (Python)                               │
│  prompt_styles · schema_utils · sql_utils             │
│  self_correction · sql_repair · schema_linking        │
│  few_shot · evaluate                                  │
└──────┬──────────────┬──────────────┬──────────────────┘
       │              │              │
  ┌────▼────┐   ┌─────▼─────┐  ┌────▼──────────┐
  │ Ollama  │   │ SQLite    │  │ metadata.db   │
  │ :11434  │   │ databases │  │ sessions,     │
  │ models  │   │ BIRD+user │  │ bookmarks,    │
  └─────────┘   └───────────┘  │ eval runs     │
                               └───────────────┘
```

### Chat pipeline (single turn)

```
User question
  → Classifier (general chat vs SQL)
    → Schema linking (optional)
    → Few-shot retrieval (optional)
    → SQL generation (n samples, major-vote)
    → Self-correction (optional, retry on error)
    → SQL repair (regex post-process)
    → Safe-mode gate (block destructive ops)
    → Execute on SQLite (read-only)
    → Summarize result in natural language
  → Streamed back over WebSocket
```

---

## Models Evaluated

| Model | Params | Accuracy (BIRD · california_schools) |
|---|---:|---:|
| **Arctic-Text2SQL-R1-7B** | 7B | **67.42%** |
| OmniSQL-7B | 7B | 57.30% |
| Qwen3-4B fine-tune (n=8 vote) | 4B | 51.69% |
| Qwen3-8B base | 8B | 40.45% |

Seven prompt style families, auto-detected per model. Five inference-time augmentations (self-correct, few-shot, schema-link, SQL repair, majority voting), all opt-in.

---

## Project Structure

```
inkling/
├── backend/                    ← FastAPI + Python research pipeline
│   ├── api/                      routers, schemas, services, storage
│   │   ├── routers/              8 HTTP/WS endpoint files
│   │   ├── schemas/              Pydantic v2 request/response models
│   │   ├── services/             12 business logic modules
│   │   └── storage/              SQLite metadata + user databases
│   ├── *.py                      research core (prompts, eval, utils)
│   ├── test_*.py                 unit + integration tests
│   ├── requirements.txt
│   ├── run-backend.bat           Windows one-shot launcher
│   ├── pull-models.bat           Ollama model puller
│   └── README.md                 full backend documentation (765 lines)
│
├── frontend/                   ← React 19 + TypeScript + Vite + Tailwind 4
│   ├── src/
│   │   ├── pages/                Landing, Setup, Chat, Eval
│   │   ├── components/           UI primitives + feature components
│   │   └── lib/                  typed API client, types, CSV export
│   ├── package.json
│   ├── run-frontend.bat          Windows one-shot launcher
│   └── README.md                 full frontend documentation (459 lines)
│
├── showcase/                   ← screenshots for documentation
├── LICENSE                       MIT
└── README.md                     this file
```

---

## Detailed Documentation

Both halves of the system have their own comprehensive README:

### [Backend README](backend/README.md) (765 lines)

Research methodology, BIRD evaluation results, system architecture with Mermaid diagrams, full API surface (36 endpoints), WebSocket event protocol, prompt style registry, safety model, internal model assignments, quick start, troubleshooting.

### [Frontend README](frontend/README.md) (459 lines)

Screen walkthroughs with screenshots, design system (color tokens, typography, Pill component), information architecture diagram, streaming state machine, per-turn agent pipeline diagram, TanStack Query integration, project structure, configuration.

---

## BIRD-dev Dataset

BIRD-dev is required **only** for the Evaluation workspace. Chat works without it against your own uploaded SQLite files.

Download from [bird-bench.github.io](https://bird-bench.github.io), then configure paths in `backend/.env` (see `backend/.env.example` for the template).

---

## License

MIT. See [LICENSE](LICENSE).

The BIRD benchmark, prompt templates from OmniSQL and Arctic-R1, and model weights retain their respective upstream licenses.

---

<p align="center">
  <i>Inkling: text-to-SQL, on your machine.</i>
</p>
