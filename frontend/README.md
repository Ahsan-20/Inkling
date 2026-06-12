# Inkling Frontend

> The React UI for **Inkling**, a privacy-preserving local text-to-SQL workspace.
> Ask a database a question in plain English; watch the SQL get written, executed, and explained, all on your machine. The matching FastAPI backend is in [`../backend/`](../backend/).

<p align="center">
  <img alt="React" src="https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=white">
  <img alt="TypeScript" src="https://img.shields.io/badge/TypeScript-6-3178C6?logo=typescript&logoColor=white">
  <img alt="Vite" src="https://img.shields.io/badge/Vite-8-646CFF?logo=vite&logoColor=white">
  <img alt="Tailwind" src="https://img.shields.io/badge/Tailwind-4-06B6D4?logo=tailwindcss&logoColor=white">
  <img alt="License" src="https://img.shields.io/badge/license-MIT-22c55e">
</p>

<p align="center">
  <img src="docs/demo.gif" alt="Inkling end-to-end demo" width="900">
</p>

<p align="center">
  <i>Demo: ask a real question, watch SQL stream in, results come back, natural-language answer renders. All local.</i>
</p>

---

> **TL;DR for Windows users.** Make sure the [backend](#10-backend) is running, then open `cmd` or PowerShell in `inkling\frontend\` and run `.\run-frontend.bat`. The UI lands at <http://localhost:5173>. See [§7 Quick start](#7-quick-start) for the full walkthrough.
>
> **Diagrams in this README** are written in Mermaid. They render automatically on GitHub. For local preview install a Mermaid-aware viewer (for example VS Code's *Markdown Preview Mermaid Support* extension).

---

## Table of Contents

1. [What this is](#1-what-this-is)
2. [Screens](#2-screens)
3. [Design system](#3-design-system)
4. [Information architecture](#4-information-architecture)
5. [Streaming and state](#5-streaming-and-state)
6. [Stack](#6-stack)
7. [Quick start](#7-quick-start)
8. [Project structure](#8-project-structure)
9. [Configuration](#9-configuration)
10. [Backend](#10-backend)
11. [Troubleshooting](#11-troubleshooting)
12. [License](#12-license)

---

## 1. What this is

Inkling is a complete frontend for a local-first text-to-SQL service. It is not a generic LLM chat client; every surface is built around the database question/answer loop:

- **Routes natural-language questions to the right model.** A classifier on the backend decides whether a message is database-relevant or general chat. The UI reflects that decision with a different turn layout, so an SQL-tuned model is never asked to handle "hi".
- **Surfaces every intermediate step.** Each turn is rendered as three collapsibles (Generated SQL, Query Result, Answer) so the user can see what the model wrote, what the query returned, and how the natural-language answer was composed.
- **Streams everything over WebSocket.** SQL generation, execution, and the natural-language summary all stream live with stage-by-stage indicators. No spinning circle for two minutes; the user always knows where the pipeline is.
- **Treats the workspace as research material.** Bookmarks, regenerate, CSV export per result, and training-data export (ChatML / Alpaca / BIRD / raw JSONL) are first-class actions.

The visual language is deliberate: a dark print-noir palette with a single oxblood accent, mono typography for technical content, and a serif wordmark. The goal is to read as a research tool rather than a generic AI chat product.

---

## 2. Screens

The frontend has four routes, each implementing one user surface. All screenshots below are from a live local run against the matching backend.

### Landing (`/`)

<img src="docs/screenshots/01-landing.jpg" alt="Landing page" width="100%">

The home screen plays a continuously looping demo of a real query against the connected database. The cycle runs through:

1. Question typed in by a blinking cursor
2. SQL generated, line by line
3. A small result table
4. A natural-language italic-serif answer
5. Timing footer with model name

A single primary CTA, `START A SESSION`, lands the user on Setup.

### Setup (`/setup`)

The workspace configurator. Three numbered steps, each with sensible defaults so a returning user is one click from the chat:

- **Step 1: Model.** Four tested-and-approved cards (Arctic-Text2SQL-R1, Qwen3:8b, OmniSQL-7B, Qwen3-4B fine-tune) with badges for `best / balanced / fast`. Models that are recommended but not installed render as "not installed" placeholders with a copy-the-pull-command button. A dropdown lets the user pick any other Ollama model.
- **Step 2: Database.** Three featured BIRD databases on cards, a dropdown for the other eight, a separate "your uploads" section for user-uploaded SQLite files (each with a delete pill), and an always-visible upload zone with stage-by-stage progress (uploading > extracting schema + samples > ready).
- **Step 3: Finalize.** Optional session name. An "advanced inference options" disclosure hides the five augmentation toggles behind a single Pill so casual users are not overwhelmed.

A persistent "continue a workspace" section at the top lists recent sessions for one-click resume (with per-card delete confirm).

### Chat (`/chat/:sessionId`)

<img src="docs/screenshots/03-chat-empty.jpg" alt="Chat empty state" width="100%">

The conversational surface. The empty state is intentional onboarding: a short product description plus three database-specific click-to-fill example prompts. Once the user sends a question, each turn renders as:

| Section | When | Treatment |
|---|---|---|
| **Question** | Always | Serif headline with an oxblood `❯` chevron |
| **Generated SQL** | SQL-mode turns | Collapsible, mono body, one-click copy |
| **Query Result** | SQL-mode turns | Collapsible, mono table with `⬇ CSV` export, capped at 50 rows on screen |
| **Answer** | All turns | Always open, full Markdown rendering (lists, bold, tables, code) |
| **Footer actions** | Always | `↻ Regenerate`, `☆ Save`, model name, elapsed time |

The header carries the brand wordmark on the left, navigation to Setup and Evaluation in the middle, a live Ollama status dot, and a workspace-level `× DELETE WORKSPACE` button on the right. A `⬇ EXPORT TRAINING DATA` menu sits next to the delete button: it offers four canonical formats (ChatML, Alpaca, BIRD, raw) and downloads a clean JSONL with schema embedded and unsuccessful turns filtered out.

### Evaluation (`/eval`)

<img src="docs/screenshots/02-evaluation.jpg" alt="Evaluation workspace" width="100%">

The benchmarking surface. A 420-pixel launch panel on the left, a runs history list with a selected-run detail panel on the right.

**Launch panel (left).** Step-numbered fields for Model, BIRD Database, Question Count (with a "use all" button that reads from `/api/eval/preview`), Difficulty (multi-select pills), and a collapsible Inference Options drawer that mirrors the chat-side augmentation toggles. A live summary line under the Start button reads `arctic-text2sql-r1-7b · california_schools · 20 questions`.

**Run detail (right).** Stat boxes for accuracy, correct/total, average time, and error count. A by-difficulty breakdown with horizontal bars colour-coded green/gold/oxblood. A scrollable per-question table with columns `# · diff · question · generated sql · time · result`; clicking any row expands it inline to show the full question, gold SQL (green-bordered box), predicted SQL (green if matched, oxblood if wrong), and the SQLite error if any. A `⬇ EXPORT CSV` button dumps the per-question table for offline analysis.

Running runs auto-poll every 2.5 seconds; the runs-history list polls every 4 seconds. You literally watch the accuracy number climb.

---

## 3. Design system

A small, opinionated palette and three typefaces. Everything that is not a button looks like print; every button is a clear bordered Pill so "is this clickable?" is answered before the cursor reaches it.

### Color tokens

| Token | Hex | Used for |
|---|---|---|
| `paper` | `#0e1117` | page background (warm dark) |
| `ink` | `#e7e6dd` | primary text (bone, not pure white) |
| `ink-soft` | `#c1c0b6` | secondary text |
| `brown` / `brown-soft` | `#87867c` / `#58574e` | captions, dividers |
| `oxblood` | `#e74c3c` | the single bright accent (CTAs, live indicators, errors) |
| `gold-bright` | `#c69c4a` | live "running" indicators |
| `stamp` | `#4a8060` | success states, "installed" badges, gold SQL boxes |

### Typography

| Family | Where |
|---|---|
| **Source Serif 4** | Wordmark, page headlines, italic captions |
| **Inter** | All UI text (buttons, body copy, labels) |
| **JetBrains Mono** | SQL, code, technical labels, table cells |

### Interactive elements

A single `Pill` component handles every secondary action across the app, with three tones (`neutral / accent / ghost`) and three sizes (`xs / sm / md`). This ensures consistent affordance: a bordered, padded shape with a visible hover state, in mono caps. The pattern is repeated everywhere from `change` in Setup to `regenerate` in Chat to `delete` in the Eval runs list.

---

## 4. Information architecture

```mermaid
flowchart LR
    Home["/ Landing<br/>animated live demo"]
    Setup["/setup<br/>model · db · finalize"]
    Chat["/chat/:sessionId<br/>conversational workspace"]
    Eval["/eval<br/>benchmark launcher + runs"]

    Home -->|Start a session| Setup
    Home -->|or run an evaluation| Eval
    Setup -->|Start a session| Chat
    Setup -->|Continue a workspace| Chat
    Chat -->|Back to setup| Setup
    Chat -->|Delete workspace| Setup
    Eval -->|Back to home| Home
    Setup -->|Back to home| Home
```

There are no nested sub-routes. Each surface owns its own top-level header so the user always sees Inkling branding, the Setup/Evaluation nav, and the live Ollama status without needing to back out.

---

## 5. Architecture

### 5.1 Frontend ↔ Backend at a glance

The frontend is a thin, typed shell over the backend. It owns no model state, no embeddings, no SQL execution; everything heavy lives behind the API surface. The frontend's job is to render the question/answer loop as it streams, and to make the augmentation toggles, schema, and session history easy to navigate.

```mermaid
flowchart LR
    Browser["Browser<br/>Chrome / Firefox / Edge"]

    subgraph FE["Frontend, this package, port 5173"]
        Pages["Pages<br/>Landing · Setup · Chat · Eval"]
        Lib["lib/api.ts<br/>typed axios client and WS handles"]
        Query["TanStack Query<br/>cache and invalidation"]
        Pages --> Lib
        Lib --> Query
    end

    subgraph BE["Backend, ../backend, port 8000"]
        FastAPI["FastAPI routers"]
        Services["Service layer<br/>chat · eval · preprocess · classifier · summarize"]
        Storage[("SQLite<br/>sessions · bookmarks · runs")]
        Ollama[("Ollama<br/>localhost:11434")]
        SQLite[("BIRD plus user SQLite DBs<br/>read-only mode")]
        FastAPI --> Services
        Services --> Storage
        Services --> Ollama
        Services --> SQLite
    end

    Browser --> Pages
    Lib -->|HTTP /api/*| FastAPI
    Lib -->|WS /ws/chat and /ws/eval| FastAPI
```

Every server fetch goes through `lib/api.ts`, which wraps `axios` with one typed function per backend route. WebSocket subscriptions are opened directly in the components that consume them (the Chat page opens `/ws/chat`; the Eval page polls HTTP instead, see [§5.3](#53-streaming-and-state)).

### 5.2 Per-turn agent pipeline

The Chat surface is the most interesting one. From the user's perspective they type a question and an answer streams back, but a single turn actually orchestrates several LLM calls on the backend; the frontend renders each one as it arrives. The diagram below traces a single turn end to end. **Solid edges are events emitted by the backend; dashed edges are UI side-effects.**

```mermaid
flowchart TB
    User([User types a question])
    ChatUI["Chat.tsx renders three collapsibles<br/>Generated SQL · Query Result · Answer"]

    User --> Send["Chat.tsx opens WS /ws/chat<br/>sends question, model_id, database_id,<br/>session_id, augmentations"]
    Send --> Classifier["Backend classify_question<br/>heuristic plus qwen3:8b fallback"]

    Classifier -->|mode_chosen general| Gen["Backend general_chat_stream<br/>user-selected model, streamed"]
    Classifier -->|mode_chosen sql| SL["Backend schema_link<br/>optional augmentation toggle"]

    SL --> FS["Backend few_shot retrieve<br/>optional, nomic-embed-text"]
    FS --> Prompt["Backend build prompt<br/>style-aware per model"]
    Prompt --> GenSQL["Backend SQL generator<br/>n samples at T, major-vote if n bigger than 1"]
    GenSQL --> SC{Self-correct optional}
    SC -->|fails| GenSQL
    SC -->|ok| Repair["Backend sql_repair<br/>optional regex post-process"]
    Repair --> Gate{Safe-mode gate}
    Gate -->|destructive| Block[blocked event]
    Gate -->|ok| Exec["Backend execute on SQLite<br/>read-only, row cap"]
    Exec -->|sqlite error| ErrLLM["Backend error explainer<br/>qwen3:8b if specialist selected"]
    Exec -->|rows| Summ["Backend summarizer<br/>qwen3:8b if specialist selected"]
    Summ --> Tokens["summary_token events<br/>repeated, streamed"]

    Gen -.-> ChatUI
    Tokens -.-> ChatUI
    GenSQL -.-> ChatUI
    Exec -.-> ChatUI
    ErrLLM -.-> ChatUI
    Block -.-> ChatUI

    ChatUI --> Done["done event<br/>finalize message,<br/>TanStack invalidates session query"]
```

The frontend never decides between general chat and SQL; it watches the `mode_chosen` event and hides or shows panels accordingly. That keeps the UI in lockstep with backend changes (a router change there ripples here automatically).

For the full set of backend service modules behind each box (`classifier_service`, `schema_linking`, `pipeline.safe_style_for`, `summarize_service._pick_summary_model`, etc.), see the backend's [§5 System architecture](../backend/README.md#5-system-architecture) and the new [§3.3 Internal model assignments](../backend/README.md#33-internal-model-assignments).

### 5.3 Streaming and state

Within Chat.tsx, state is held in a single `pending` reducer per turn. Each event from the WebSocket transitions the reducer through stages and accretes payload onto the turn (SQL string, result columns/rows, streamed answer tokens). The state machine looks like this:

```mermaid
flowchart TB
    Send[User hits Enter]
    Send --> WS[Open ws://.../ws/chat]
    WS --> Init["Send {question, model_id, database_id, session_id, augmentations}"]
    Init --> Cls{Receive events}
    Cls -->|"stage: classifying"| UI1["Header shows 'routing the question'"]
    Cls -->|"mode_chosen: general"| GenPath[Hide SQL+Result panels]
    Cls -->|"mode_chosen: sql"| SqlPath[Show all three collapsibles]
    SqlPath --> SqlReady["sql_ready · fill Generated SQL"]
    SqlReady --> Rows["rows_ready · fill Query Result"]
    Rows --> Sum["stage: summarizing"]
    Sum --> Tok["summary_token (repeated) · append to Answer"]
    GenPath --> Tok
    Tok --> Done["done · finalize message + invalidate session query"]
    Done --> Close[WS closes]
```

Once `done` arrives, TanStack Query refetches the session and the new message becomes part of permanent history. Errors at any stage move the turn to a typed error state: `error_result` for SQL failures (carries a generated plain-English explanation), `blocked` for safety refusals, `error` for connection drops.

The Evaluation surface uses HTTP polling instead of a WebSocket (2.5 s interval for the active run, 4 s interval for the runs list); the backend WebSocket `/ws/eval/{run_id}` exists but plain polling is simpler and indistinguishable on a wall clock for this workload.

---

## 6. Stack

| Concern | Library | Why |
|---|---|---|
| Build / dev server | Vite 8 | Instant HMR, native ESM, env loading |
| Framework | React 19 | Concurrent rendering helps the streaming chat surface |
| Language | TypeScript 6 | Typed Pydantic-equivalent payloads end to end |
| Styling | Tailwind 4 (CSS-only) | Theme tokens live in `index.css`, no `tailwind.config.js` |
| Routing | React Router 7 | Four straightforward routes |
| Server state | TanStack Query 5 | Cache invalidation handles regenerate + bookmarks + sessions list cleanly |
| HTTP | axios | Multipart upload progress, abort controllers |
| Animation | Framer Motion 11 | Entrance + collapsible transitions, kept restrained |
| Markdown | react-markdown + remark-gfm | Renders the natural-language answer with proper lists / tables / code |
| Fonts | `@fontsource/*` | Source Serif 4, Inter, JetBrains Mono, bundled and self-hosted |

No state management library (Redux/Zustand/etc.) is used; all server state is in TanStack Query and all local UI state is component-scoped.

---

## 7. Quick start

### 7.1 Prerequisites

- **Node.js 18+** (tested on 24.x / Windows 11)
- The matching **[Inkling backend](#10-backend)** running on `http://localhost:8000`
- A modern browser (Chrome / Firefox / Edge)

### 7.2 The one-liner (Windows)

From a `cmd` or PowerShell prompt **inside `inkling\frontend\`**:

```powershell
.\run-frontend.bat
```

The script does the following:

1. Verifies Node.js is on `PATH` and exits with a clear message if not.
2. Runs `npm install` if `node_modules` is missing.
3. Probes the backend at `http://localhost:8000` and warns (but does not exit) if unreachable.
4. Starts the Vite dev server on `http://localhost:5173`.

### 7.3 Manual setup (any OS)

```powershell
# from inkling\frontend\
npm install
npm run dev
# open http://localhost:5173
```

### 7.4 Production build

```powershell
npm run build      # type-checks, then bundles into dist/
npm run preview    # serves the production build locally for verification
```

The `dist/` folder is gitignored and contains hashed static assets safe to deploy to any static host.

---

## 8. Project structure

```
frontend/
├── public/                       # static assets served as-is
├── docs/
│   └── screenshots/              # images used by this README
├── src/
│   ├── main.tsx                  # entry: routers + TanStack Query provider
│   ├── App.tsx                   # route table
│   ├── index.css                 # Tailwind tokens, fonts, keyframes
│   ├── lib/
│   │   ├── api.ts                # axios client + typed endpoint wrappers
│   │   ├── types.ts              # TypeScript types mirroring backend Pydantic
│   │   └── csv.ts                # client-side CSV export utility
│   ├── pages/
│   │   ├── Landing.tsx           # animated live demo
│   │   ├── Setup.tsx             # workspace configurator
│   │   ├── SetupWidgets.tsx      # extracted Setup sub-components
│   │   ├── Chat.tsx              # conversational workspace
│   │   └── Eval.tsx              # evaluation workspace
│   └── components/
│       ├── ui/
│       │   ├── Pill.tsx          # the single button primitive
│       │   ├── Collapsible.tsx   # the SQL/Result/Answer panel
│       │   └── Markdown.tsx      # styled react-markdown wrapper
│       ├── LiveDemo.tsx          # animated landing-page demo loop
│       ├── SchemaPanel.tsx       # database schema viewer in chat
│       ├── RecentSessions.tsx    # "continue a workspace" cards
│       ├── UploadPanel.tsx       # database upload + progress
│       ├── Dropdown.tsx          # accessible custom dropdown
│       └── TrainingExportMenu.tsx # JSONL export menu in chat header
├── .env.example                  # copy to .env.local to override backend URL
├── .gitignore
├── eslint.config.js
├── index.html
├── package.json
├── package-lock.json
├── tsconfig.json · tsconfig.app.json · tsconfig.node.json
├── vite.config.ts                # reads VITE_BACKEND_URL, sets dev proxy
├── run-frontend.bat              # Windows one-shot launcher
└── README.md                     # this file
```

---

## 9. Configuration

Almost no configuration is required. The frontend assumes a backend at `http://localhost:8000` by default, which matches the [backend's default port](#10-backend). To point at a different backend host:

1. Copy the template:
   ```powershell
   copy .env.example .env.local
   ```
2. Edit `.env.local`:
   ```
   VITE_BACKEND_URL=http://your-host:8000
   ```
3. Restart `npm run dev`.

The `.env.local` file is gitignored, so the override stays local to your machine. The Vite dev proxy reads this value at startup and routes both HTTP (`/api/*`) and WebSocket (`/ws/*`) traffic to it; the WebSocket scheme is derived automatically by swapping `http` for `ws`.

| Variable | Default | Purpose |
|---|---|---|
| `VITE_BACKEND_URL` | `http://localhost:8000` | Where the Inkling backend lives. HTTP and WS are both routed through this. |
| `VITE_PORT` | `5173` | Port the dev server binds to. |

---

## 10. Backend

This frontend is one half of a pair. The other half is the **Inkling Backend**, a FastAPI service that:

- Lists installed Ollama models with auto-detected prompt styles
- Catalogs BIRD-dev databases plus user-uploaded SQLite files
- Runs the classifier-routed chat pipeline (general chat OR full SQL generation with safety, augmentations, streaming)
- Runs benchmark evaluation runs over BIRD-dev with per-question streaming progress
- Persists sessions, messages, bookmarks, and evaluation runs in SQLite
- Exports session history as JSONL in four canonical training-data formats

The backend lives at [`../backend/`](../backend/) in this monorepo (it is not a separate package). See [`../backend/README.md`](../backend/README.md) for the full setup story, including the BIRD-dev dataset, the four canonical Ollama models, and the hidden internal model assignments (classifier, summarizer, embedder).

**Quick start for the backend on Windows:**

```powershell
cd ..\backend
.\pull-models.bat     # one-shot Ollama model puller (~19 GB)
.\run-backend.bat     # venv + deps + uvicorn on http://localhost:8000
```

Once the backend is up at `http://localhost:8000`, this frontend's `.\run-frontend.bat` will pick it up automatically.

---

## 11. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| Page loads but every API call fails | Backend not running | Start the backend (`cd ..\backend && run-backend.bat`) and refresh |
| `ollama · offline` in the header | Ollama is not running | Start Ollama (tray app on Win/Mac, or `ollama serve`) |
| Schema panel empty / 404 errors | Wrong `VITE_BACKEND_URL` | Check `.env.local`; restart `npm run dev` after editing |
| `Port 5173 is already in use` | Another Vite dev server is running | Stop it or set `VITE_PORT=5174` in `.env.local` |
| Build fails with `Cannot find module 'react-markdown'` | `node_modules` missing or partial | Delete `node_modules/` and rerun `npm install` |
| Chat regenerate button does nothing | Backend is still finishing a prior turn | The button is disabled until any in-flight stream completes |
| Diagrams in this README don't render in my editor | The README uses Mermaid; many local viewers don't support it | They render natively on GitHub. For local preview install a Mermaid-aware viewer (VS Code's *Markdown Preview Mermaid Support* extension works well) |

---

## 12. License

This repository is released under the MIT License. See `LICENSE` for details.

Fonts are bundled via `@fontsource` packages under their respective open-source licenses (Source Serif 4: SIL OFL; Inter: SIL OFL; JetBrains Mono: SIL OFL).

---

<p align="center">
  <i>Inkling: text-to-SQL, on your machine.</i>
</p>
