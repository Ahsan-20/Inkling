import { forwardRef, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import clsx from "clsx";
import {
  getSession, deleteSession,
  createBookmark, listBookmarks, deleteBookmark,
} from "@/lib/api";
import type {
  MessageSummary, SessionDetail, AugmentationOptions,
} from "@/lib/types";
import { Pill } from "@/components/ui/Pill";
import { Collapsible, type StepStatus } from "@/components/ui/Collapsible";
import { Markdown } from "@/components/ui/Markdown";
import { SchemaPanel } from "@/components/SchemaPanel";
import { TrainingExportMenu } from "@/components/TrainingExportMenu";
import { downloadCsv, safeFilenameSlug } from "@/lib/csv";

const cn = clsx;

type StreamStage =
  | "idle" | "classifying" | "schema_linking"
  | "generating" | "executing" | "summarizing"
  | "explaining_error" | "blocked" | "done" | "error";

type ChatMode = "sql" | "general" | "unknown";

type PendingMessage = {
  question: string;
  stage: StreamStage;
  mode: ChatMode;
  sql_generated?: string;
  sql_executed?: string;
  result_columns?: string[];
  result_rows?: (string | number | null)[][];
  result_row_count?: number;
  result_truncated?: boolean;
  natural_answer: string;
  error?: string | null;
  error_explanation?: string | null;
  blocked_reason?: string | null;
  model_id: string;
  started_at: number;
  finished_at?: number;
};

function shortModel(modelId: string): string {
  if (!modelId) return "";
  const base = modelId.split("/").pop() ?? modelId;
  return base.replace(/-gguf.*$/i, "").replace(/:latest$/, "");
}

function stageRunningLabel(s: StreamStage): string {
  switch (s) {
    case "classifying":       return "routing the question";
    case "schema_linking":    return "filtering schema";
    case "generating":        return "writing SQL";
    case "executing":         return "running the query";
    case "summarizing":       return "composing the answer";
    case "explaining_error":  return "explaining the error";
    default:                  return "thinking";
  }
}

function formatTime(iso: string | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function inferMode(m: MessageSummary): ChatMode {
  if (m.applied?.style_used === "general_chat") return "general";
  if (m.sql_executed) return "sql";
  return "sql";
}

export default function Chat() {
  const { sessionId } = useParams<{ sessionId: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const sessionQuery = useQuery({
    queryKey: ["session", sessionId],
    queryFn: () => getSession(sessionId!),
    enabled: !!sessionId,
  });
  const session = sessionQuery.data ?? null;

  const bookmarksQuery = useQuery({
    queryKey: ["bookmarks", sessionId],
    queryFn: () => listBookmarks({ session_id: sessionId }),
    enabled: !!sessionId,
  });
  const bookmarkedMessageIds = useMemo(() => {
    const set = new Set<string>();
    const map = new Map<string, string>();
    (bookmarksQuery.data ?? []).forEach((b) => {
      if (b.message_id) { set.add(b.message_id); map.set(b.message_id, b.id); }
    });
    return { set, map };
  }, [bookmarksQuery.data]);

  const [pending, setPending] = useState<PendingMessage | null>(null);
  const [input, setInput]     = useState("");
  const wsRef = useRef<WebSocket | null>(null);
  const scrollerRef    = useRef<HTMLDivElement | null>(null);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const inputRef       = useRef<HTMLTextAreaElement | null>(null);

  const deleteMut = useMutation({
    mutationFn: () => deleteSession(sessionId!),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["sessions"] });
      navigate("/setup");
    },
  });

  const isStreaming = !!pending && pending.stage !== "done" && pending.stage !== "error";

  useEffect(() => {
    if (messagesEndRef.current) {
      messagesEndRef.current.scrollIntoView({ behavior: "smooth", block: "end" });
    }
  }, [session?.messages.length, pending?.stage]);

  useEffect(() => () => { wsRef.current?.close(); wsRef.current = null; }, []);

  function autosize(el: HTMLTextAreaElement) {
    el.style.height = "auto";
    el.style.height = Math.min(el.scrollHeight, 200) + "px";
  }

  function handleKey(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      send();
    }
  }

  function sendQuestion(question: string) {
    if (!question.trim() || !session || isStreaming) return;
    const q = question.trim();

    setPending({
      question: q,
      stage: "classifying",
      mode: "unknown",
      natural_answer: "",
      model_id: session.model_id,
      started_at: Date.now(),
    });

    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(`${proto}//${location.host}/ws/chat`);
    wsRef.current = ws;

    ws.onopen = () => {
      const payload: {
        question: string; model_id: string; database_id: string; session_id: string;
        augmentations?: AugmentationOptions; style_override?: string;
      } = {
        question: q,
        model_id: session.model_id,
        database_id: session.database_id,
        session_id: session.id,
      };
      if (session.augmentations) payload.augmentations = session.augmentations;
      if (session.style_override) payload.style_override = session.style_override;
      ws.send(JSON.stringify(payload));
    };

    ws.onmessage = (e) => {
      try { handleEvent(JSON.parse(e.data)); } catch { /* ignore */ }
    };
    ws.onerror = () => {
      setPending((p) => p ? { ...p, stage: "error", error: "Connection error." } : null);
    };
    ws.onclose = () => {
      setPending((p) => {
        if (!p) return null;
        if (p.stage === "done" || p.stage === "error") return p;
        return { ...p, stage: "error", error: "Connection closed unexpectedly." };
      });
      wsRef.current = null;
    };
  }

  function send() {
    if (!input.trim() || !session || isStreaming) return;
    const question = input.trim();
    setInput("");
    if (inputRef.current) autosize(inputRef.current);
    sendQuestion(question);
  }

  function handleRegenerate(questionText: string) {
    if (isStreaming) return;
    sendQuestion(questionText);
  }

  // ── Atomic swap: pending → real message ──
  // 1. When pending reaches "done", kick off a session refetch.
  // 2. Keep showing PendingTurnCard until session.messages confirms
  //    the real message has arrived.
  // 3. At that point, clear pending in the same render cycle.
  //    displayMessages hides the duplicate during the overlap window.
  const pendingDoneRef = useRef(false);

  useEffect(() => {
    if (pending?.stage === "done" && !pendingDoneRef.current) {
      pendingDoneRef.current = true;
      queryClient.invalidateQueries({ queryKey: ["session", sessionId] });
    }
    if (!pending) {
      pendingDoneRef.current = false;
    }
  }, [pending?.stage, queryClient, sessionId]);

  // Once the refetch brings in the real message, clear pending.
  useEffect(() => {
    if (!pending || pending.stage !== "done" || !session) return;
    const lastMsg = session.messages[session.messages.length - 1];
    if (lastMsg && lastMsg.question === pending.question) {
      setPending(null);
    }
  }, [pending, session?.messages]);

  // Messages to display — filter out the last one if pending is still
  // active and matches it (prevents showing both at the same time).
  const displayMessages = useMemo(() => {
    if (!session) return [];
    const msgs = session.messages;
    if (
      pending &&
      msgs.length > 0 &&
      msgs[msgs.length - 1].question === pending.question
    ) {
      return msgs.slice(0, -1);
    }
    return msgs;
  }, [session, pending]);

  function handleEvent(ev: { type: string; [k: string]: unknown }) {
    setPending((p) => {
      if (!p) return null;
      switch (ev.type) {
        case "stage":
          return { ...p, stage: ev.stage as StreamStage };
        case "mode_chosen":
          return { ...p, mode: ev.mode as ChatMode };
        case "sql_ready":
          return {
            ...p,
            sql_generated: ev.sql_generated as string,
            sql_executed:  ev.sql_executed  as string,
          };
        case "rows_ready":
          return {
            ...p,
            result_columns: ev.columns as string[],
            result_rows: ev.rows as (string|number|null)[][],
            result_row_count: ev.row_count as number,
            result_truncated: ev.truncated as boolean,
          };
        case "summary_token":
          return { ...p, natural_answer: p.natural_answer + (ev.text as string) };
        case "error_result":
          return {
            ...p, stage: "done",
            error: ev.error as string,
            error_explanation: (ev.explanation as string) ?? null,
            finished_at: Date.now(),
          };
        case "blocked":
          return { ...p, stage: "blocked", blocked_reason: ev.reason as string };
        case "done": {
          const resp = ev.response as {
            natural_answer: string;
            result_columns?: string[];
            result_rows?: (string|number|null)[][];
            result_row_count?: number;
          };
          return {
            ...p, stage: "done" as const,
            natural_answer: resp.natural_answer,
            result_columns: resp.result_columns ?? p.result_columns,
            result_rows:    resp.result_rows    ?? p.result_rows,
            result_row_count: resp.result_row_count ?? p.result_row_count,
            finished_at: Date.now(),
          };
        }
        case "error":
          return { ...p, stage: "error", error: ev.detail as string };
        default:
          return p;
      }
    });
  }

  function clearPending() { setPending(null); }

  if (!sessionId) return <Centered>Session id missing.</Centered>;
  if (sessionQuery.isLoading) return <Centered>loading workspace…</Centered>;
  if (sessionQuery.isError || !session) {
    return (
      <Centered>
        <div className="text-center">
          <div className="font-sans font-semibold text-[1.6rem] mb-2 text-ink">Workspace not found.</div>
          <div className="font-mono text-[11px] tracking-[0.2em] uppercase text-brown mb-6">
            it may have been deleted or never existed
          </div>
          <Pill onClick={() => navigate("/setup")} tone="accent" leadingIcon={<span>←</span>}>
            back to setup
          </Pill>
        </div>
      </Centered>
    );
  }

  const totalTurns = displayMessages.length + (pending ? 1 : 0);

  return (
    <div className="relative h-screen w-full bg-paper text-ink flex flex-col">
      <Header
        session={session}
        deleting={deleteMut.isPending}
        onDelete={() => deleteMut.mutate()}
        turnsCount={session.messages.length}
      />

      <div ref={scrollerRef} className="flex-1 overflow-y-auto">
        <div className="mx-auto max-w-[860px] px-10 pt-8 pb-8">
          <SchemaPanel dbId={session.database_id} />

          {session.messages.length === 0 && !pending && (
            <EmptyState
              modelId={session.model_id}
              dbId={session.database_id}
              onPickPrompt={(q) => {
                setInput(q);
                setTimeout(() => {
                  inputRef.current?.focus();
                  if (inputRef.current) autosize(inputRef.current);
                }, 0);
              }}
            />
          )}

          <div className="space-y-12">
            {displayMessages.map((m, i) => (
              <TurnCard
                key={m.id}
                turnNumber={i + 1}
                question={m.question}
                createdAt={m.created_at}
                model={shortModel(session.model_id)}
                mode={inferMode(m)}
                state="done"
                sqlExecuted={m.sql_executed}
                resultColumns={m.result_columns}
                resultRows={m.result_rows}
                resultRowCount={m.result_row_count}
                resultTruncated={m.result_truncated}
                answer={m.natural_answer ?? ""}
                error={m.error}
                errorExplanation={m.error_explanation}
                styleUsed={m.applied?.style_used ?? null}
                actions={
                  <TurnActions
                    messageId={m.id}
                    sessionId={session.id}
                    questionText={m.question}
                    isBookmarked={bookmarkedMessageIds.set.has(m.id)}
                    bookmarkId={bookmarkedMessageIds.map.get(m.id) ?? null}
                    onRegenerate={handleRegenerate}
                    canRegenerate={!isStreaming}
                  />
                }
              />
            ))}

            {/* PendingTurnCard stays visible at ALL stages including "done"
                until the real message lands in session.messages */}
            {pending && (
              <PendingTurnCard
                key="pending"
                turnNumber={totalTurns}
                pending={pending}
                onDismiss={pending.stage === "error" ? clearPending : undefined}
              />
            )}
          </div>

          <div ref={messagesEndRef} className="h-1" />
        </div>
      </div>

      <ChatInputBar
        ref={inputRef}
        value={input}
        onChange={setInput}
        onKeyDown={handleKey}
        onSubmit={send}
        disabled={isStreaming}
        streaming={isStreaming}
        stage={pending?.stage}
      />
    </div>
  );
}

function Centered({ children }: { children: React.ReactNode }) {
  return (
    <main className="relative h-screen w-full bg-paper text-ink flex items-center justify-center">
      <div className="font-mono text-[11px] tracking-[0.2em] uppercase text-brown">{children}</div>
    </main>
  );
}

function Header({
  session, deleting, onDelete, turnsCount,
}: {
  session: SessionDetail;
  deleting: boolean;
  onDelete: () => void;
  turnsCount: number;
}) {
  const [confirming, setConfirming] = useState(false);

  const ollamaQuery = useQuery({
    queryKey: ["ollama-status"],
    queryFn: async () => {
      try {
        const r = await fetch("/api/models");
        return r.ok ? "ready" : "offline";
      } catch { return "offline"; }
    },
    refetchInterval: 15000,
  });
  const ollamaReady = ollamaQuery.data === "ready";

  function clickDelete() {
    if (!confirming) {
      setConfirming(true);
      setTimeout(() => setConfirming(false), 3000);
      return;
    }
    onDelete();
  }

  return (
    <header className="sticky top-0 z-20 bg-paper border-b-2 border-ink/15">
      <div className="border-b border-ink/10">
        <div className="mx-auto max-w-[1180px] px-10 py-2 flex items-center justify-between gap-4">
          <Link
            to="/"
            className="group inline-flex items-baseline gap-3 font-serif font-bold text-[20px] text-oxblood hover:text-ink transition-colors"
          >
            <span>Inkling</span>
            <span className="font-mono text-[9.5px] tracking-[0.26em] uppercase text-brown-soft group-hover:text-brown transition-colors">
              · v0.1 · local
            </span>
          </Link>
          <div className="flex items-center gap-6 font-mono text-[9.5px] tracking-[0.24em] uppercase">
            <Link to="/setup" className="text-brown hover:text-ink transition-colors">
              setup
            </Link>
            <Link to="/eval" className="text-brown hover:text-ink transition-colors">
              evaluation
            </Link>
            <span className="flex items-center gap-2 text-brown-soft">
              <span className={cn(
                "inline-block w-1.5 h-1.5 rounded-full",
                ollamaReady ? "bg-stamp live-dot" : "bg-oxblood",
              )} />
              {ollamaReady ? "ollama · ready" : "ollama · offline"}
            </span>
          </div>
        </div>
      </div>

      <div className="mx-auto max-w-[1180px] px-10 py-4 flex items-center justify-between gap-6">
        <div className="flex items-center gap-5 min-w-0 flex-1">
          <Link
            to="/setup"
            className="inline-flex items-center gap-2 px-3 py-[6px] border border-ink/45 bg-paper text-ink hover:bg-ink hover:text-paper font-mono text-[10px] tracking-[0.18em] uppercase transition-colors flex-shrink-0"
          >
            <span>←</span>
            <span>Setup</span>
          </Link>
          <div className="min-w-0 flex-1">
            <div className="font-sans font-semibold text-[17px] text-ink truncate leading-tight">
              {session.name}
            </div>
            <div className="mt-1 font-mono text-[10px] tracking-[0.18em] uppercase text-brown flex items-center gap-2 truncate">
              <span className="truncate">{shortModel(session.model_id)}</span>
              <span className="text-brown-soft/40">·</span>
              <span className="truncate">{session.database_id}</span>
              <span className="text-brown-soft/40">·</span>
              <span className={turnsCount === 0 ? "italic text-brown-soft" : ""}>
                {turnsCount === 0 ? "no turns yet" : `${turnsCount} ${turnsCount === 1 ? "turn" : "turns"}`}
              </span>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2 flex-shrink-0">
          <TrainingExportMenu sessionId={session.id} disabled={turnsCount === 0} />
          {confirming ? (
            <>
              <button
                type="button"
                onClick={clickDelete}
                disabled={deleting}
                className={cn(
                  "px-3 py-[7px] border-2 border-oxblood bg-oxblood text-paper",
                  "font-mono text-[10px] tracking-[0.18em] uppercase hover:bg-oxblood/85 transition-colors",
                  deleting && "opacity-50 cursor-wait",
                )}
              >
                {deleting ? "deleting…" : "✓ confirm delete"}
              </button>
              <button
                type="button"
                onClick={() => setConfirming(false)}
                className="px-3 py-[7px] border border-ink/45 bg-paper text-ink hover:bg-ink hover:text-paper font-mono text-[10px] tracking-[0.18em] uppercase transition-colors"
              >
                cancel
              </button>
            </>
          ) : (
            <button
              type="button"
              onClick={clickDelete}
              className="inline-flex items-center gap-2 px-3 py-[7px] border border-oxblood/60 text-oxblood bg-oxblood/[0.05] hover:border-oxblood hover:bg-oxblood hover:text-paper font-mono text-[10px] tracking-[0.18em] uppercase transition-colors"
            >
              <span>×</span>
              <span>Delete Workspace</span>
            </button>
          )}
        </div>
      </div>
    </header>
  );
}

const EXAMPLE_PROMPTS: Record<string, string[]> = {
  california_schools: [
    "How many schools have an average SAT reading score above 600?",
    "Which district has the most schools with free meal counts over 500?",
    "Top 3 counties by average enrollment.",
  ],
  card_games: [
    "How many cards are legal in standard format?",
    "List the top 5 most expensive foil cards.",
    "Which sets released in 2018 had the most rare cards?",
  ],
  european_football_2: [
    "Which team has the highest win rate at home?",
    "Top 5 players by overall rating in 2015.",
    "Average goals per match in the Premier League by season.",
  ],
};

const FALLBACK_PROMPTS = [
  "How many rows are in the largest table?",
  "List the column names of every table.",
  "Show me a small sample of the data.",
];

function EmptyState({
  modelId, dbId, onPickPrompt,
}: {
  modelId: string;
  dbId: string;
  onPickPrompt: (q: string) => void;
}) {
  const prompts = EXAMPLE_PROMPTS[dbId] ?? FALLBACK_PROMPTS;
  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4 }}
      className="py-8 mb-10 border-b border-ink/15"
    >
      <div className="font-mono text-[10px] tracking-[0.28em] uppercase text-oxblood mb-3">
        new workspace · turn 00
      </div>
      <h2 className="font-sans font-semibold text-[1.8rem] leading-[1.2] text-ink mb-2">
        Ask a question about <span className="text-oxblood">{dbId}</span>
      </h2>
      <p className="font-sans text-[14px] leading-[1.6] text-brown max-w-[60ch] mb-7">
        Plain English. Inkling routes general chitchat to a general-purpose model and database
        questions through your SQL model, runs the query, and reads back the answer. Nothing leaves
        your machine.
      </p>

      <div className="font-mono text-[10px] tracking-[0.22em] uppercase text-brown mb-3">
        try one of these
      </div>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-3 mb-5">
        {prompts.map((p) => (
          <button
            key={p}
            type="button"
            onClick={() => onPickPrompt(p)}
            className="text-left p-3.5 border border-ink/20 hover:border-ink/60 hover:bg-ink/[0.03] bg-paper font-sans text-[13px] leading-[1.45] text-ink transition-colors"
          >
            <span className="text-oxblood mr-2">❯</span>
            {p}
          </button>
        ))}
      </div>

      <div className="font-mono text-[10px] tracking-[0.18em] uppercase text-brown-soft">
        model · {shortModel(modelId)} · responses stream live
      </div>
    </motion.div>
  );
}

function TurnHeader({
  number, time, model, elapsedMs, mode,
}: {
  number: number;
  time?: string;
  model?: string;
  elapsedMs?: number;
  mode?: ChatMode;
}) {
  const parts: string[] = [];
  if (time) parts.push(time);
  if (model) parts.push(model);
  if (elapsedMs != null) parts.push(`${(elapsedMs/1000).toFixed(2)}s`);
  if (mode === "general") parts.push("general chat");

  return (
    <div className="flex items-baseline justify-between gap-6 border-b border-ink/15 pb-2 mb-4">
      <span className="font-mono text-[11px] tracking-[0.24em] uppercase font-medium text-oxblood">
        Turn {String(number).padStart(2, "0")}
      </span>
      {parts.length > 0 && (
        <span className="font-mono text-[10px] tracking-[0.18em] uppercase text-brown-soft">
          {parts.join(" · ")}
        </span>
      )}
    </div>
  );
}

function QuestionBlock({ question, live }: { question: string; live?: boolean }) {
  return (
    <div className="mb-4 flex items-start gap-3">
      <span className="flex-shrink-0 font-mono text-[20px] leading-none text-oxblood mt-1 select-none">❯</span>
      <div className="flex-1 min-w-0">
        <div className="font-sans font-medium text-[18px] leading-[1.4] text-ink">
          {question}
        </div>
        {live && (
          <div className="mt-1.5 flex items-center gap-2 font-mono text-[9.5px] tracking-[0.22em] uppercase text-gold-bright">
            <span className="inline-block w-1.5 h-1.5 rounded-full bg-gold-bright live-dot" />
            live
          </div>
        )}
      </div>
    </div>
  );
}

function TurnCard({
  turnNumber, question, createdAt, model, mode, state,
  sqlExecuted, resultColumns, resultRows, resultRowCount, resultTruncated,
  answer, error, errorExplanation, styleUsed, actions, elapsedMs,
}: {
  turnNumber: number;
  question: string;
  createdAt?: string;
  model: string;
  mode: ChatMode;
  state: "done";
  sqlExecuted: string | null;
  resultColumns: string[];
  resultRows: (string|number|null)[][];
  resultRowCount: number;
  resultTruncated?: boolean;
  answer: string;
  error: string | null;
  errorExplanation: string | null;
  styleUsed: string | null;
  actions: React.ReactNode;
  elapsedMs?: number;
}) {
  void state;
  return (
    <article>
      <TurnHeader
        number={turnNumber}
        time={createdAt ? formatTime(createdAt) : undefined}
        model={styleUsed === "general_chat" ? model : model}
        elapsedMs={elapsedMs}
        mode={mode}
      />

      <QuestionBlock question={question} />

      <div className="space-y-2">
        {error ? (
          <ErrorBlock error={error} explanation={errorExplanation} sql={sqlExecuted} />
        ) : (
          <>
            {mode !== "general" && sqlExecuted && (
              <Collapsible
                title="Generated SQL"
                status="done"
                subtitle={firstLine(sqlExecuted)}
                defaultOpen={false}
              >
                <SQLBody sql={sqlExecuted} />
              </Collapsible>
            )}

            {mode !== "general" && resultColumns.length > 0 && (
              <Collapsible
                title="Query Result"
                status="done"
                subtitle={`${resultRowCount} row${resultRowCount === 1 ? "" : "s"} · ${resultColumns.length} column${resultColumns.length === 1 ? "" : "s"}`}
                defaultOpen={false}
              >
                <ResultBody
                  columns={resultColumns}
                  rows={resultRows}
                  rowCount={resultRowCount}
                  truncated={resultTruncated}
                  exportName={`turn-${turnNumber}-result`}
                />
              </Collapsible>
            )}

            {answer && (
              <Collapsible title="Answer" status="done" defaultOpen={true}>
                <AnswerBody answer={answer} />
              </Collapsible>
            )}
          </>
        )}
      </div>

      <div className="mt-4">{actions}</div>
    </article>
  );
}

function PendingTurnCard({
  turnNumber, pending: p, onDismiss,
}: {
  turnNumber: number;
  pending: PendingMessage;
  onDismiss?: () => void;
}) {
  const live = p.stage !== "done" && p.stage !== "error";
  const general = p.mode === "general";

  const sqlStatus: StepStatus =
    p.error ? "skipped"
    : general ? "skipped"
    : p.sql_executed ? "done"
    : (p.stage === "generating" || p.stage === "schema_linking" || p.stage === "classifying") ? "running"
    : "pending";

  const dataStatus: StepStatus =
    p.error && !p.result_columns ? "skipped"
    : general ? "skipped"
    : p.result_columns ? "done"
    : p.stage === "executing" ? "running"
    : sqlStatus === "done" ? "running"
    : "pending";

  const answerStatus: StepStatus =
    p.error ? (p.error_explanation ? "done" : "error")
    : p.stage === "done" ? "done"
    : (p.stage === "summarizing" || p.natural_answer.length > 0) ? "running"
    : dataStatus === "done" ? "running"
    : "pending";

  const elapsedMs = p.finished_at ? p.finished_at - p.started_at : undefined;

  const runningLabel = stageRunningLabel(p.stage);

  return (
    <motion.article
      initial={{ opacity: 0, y: 4 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0 }}
      transition={{ duration: 0.3 }}
    >
      <TurnHeader
        number={turnNumber}
        model={shortModel(p.model_id)}
        elapsedMs={elapsedMs}
        mode={p.mode}
      />

      <QuestionBlock question={p.question} live={live} />

      {p.mode === "unknown" && !p.error && (
        <div className="mb-3 font-mono text-[10.5px] tracking-[0.18em] uppercase text-brown">
          <span className="inline-block w-1.5 h-1.5 rounded-full bg-gold-bright live-dot align-middle mr-2" />
          {runningLabel}…
        </div>
      )}

      <div className="space-y-2">
        {p.error ? (
          <ErrorBlock error={p.error} explanation={p.error_explanation} sql={p.sql_executed ?? p.sql_generated ?? null} />
        ) : (
          <>
            {!general && (
              <Collapsible
                title={sqlStatus === "running" ? "Generating SQL" : "Generated SQL"}
                status={sqlStatus}
                subtitle={sqlStatus === "running" ? "writing the query…" : (p.sql_executed ? firstLine(p.sql_executed) : null)}
                defaultOpen={false}
              >
                {p.sql_executed
                  ? <SQLBody sql={p.sql_executed} />
                  : <span className="font-mono text-[12px] text-brown italic">waiting for the model…</span>}
              </Collapsible>
            )}

            {!general && (
              <Collapsible
                title={dataStatus === "running" ? "Running Query" : "Query Result"}
                status={dataStatus}
                subtitle={
                  dataStatus === "running" ? "executing against the database…"
                  : p.result_columns ? `${p.result_row_count ?? 0} row${p.result_row_count === 1 ? "" : "s"} · ${p.result_columns.length} column${p.result_columns.length === 1 ? "" : "s"}`
                  : null
                }
                defaultOpen={false}
              >
                {p.result_columns && p.result_columns.length > 0
                  ? <ResultBody
                      columns={p.result_columns}
                      rows={p.result_rows ?? []}
                      rowCount={p.result_row_count ?? 0}
                      truncated={p.result_truncated}
                      exportName={`turn-${turnNumber}-result`}
                    />
                  : <span className="font-mono text-[12px] text-brown italic">waiting…</span>}
              </Collapsible>
            )}

            <Collapsible
              title={answerStatus === "running" ? "Composing Answer" : "Answer"}
              status={answerStatus}
              subtitle={answerStatus === "running" && !p.natural_answer ? "drafting…" : null}
              defaultOpen={true}
              forceOpen={true}
            >
              {p.natural_answer
                ? <AnswerBody answer={p.natural_answer} streaming={answerStatus === "running"} />
                : <span className="font-sans text-[14px] text-brown italic">drafting the answer…</span>}
            </Collapsible>
          </>
        )}
      </div>

      <div className="mt-4 flex items-center gap-3 flex-wrap">
        {onDismiss && (
          <Pill onClick={onDismiss} size="xs">
            dismiss
          </Pill>
        )}
      </div>
    </motion.article>
  );
}

function TurnActions({
  messageId, sessionId, questionText, isBookmarked, bookmarkId,
  onRegenerate, canRegenerate,
}: {
  messageId: string;
  sessionId: string;
  questionText: string;
  isBookmarked: boolean;
  bookmarkId: string | null;
  onRegenerate: (question: string) => void;
  canRegenerate: boolean;
}) {
  const queryClient = useQueryClient();
  const bookmarkMut = useMutation({
    mutationFn: async () => {
      if (isBookmarked && bookmarkId) { await deleteBookmark(bookmarkId); return null; }
      return createBookmark({
        name: (questionText || "saved answer").slice(0, 80),
        message_id: messageId,
        session_id: sessionId,
      });
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["bookmarks", sessionId] }),
  });

  return (
    <div className="flex items-center gap-2 flex-wrap">
      <Pill
        onClick={() => onRegenerate(questionText)}
        disabled={!canRegenerate}
        size="sm"
        leadingIcon={<span>↻</span>}
      >
        {canRegenerate ? "Regenerate" : "regenerating…"}
      </Pill>
      <Pill
        onClick={() => bookmarkMut.mutate()}
        disabled={bookmarkMut.isPending}
        size="sm"
        tone={isBookmarked ? "accent" : "neutral"}
        leadingIcon={<span>{isBookmarked ? "★" : "☆"}</span>}
      >
        {isBookmarked ? "Saved" : "Save"}
      </Pill>
    </div>
  );
}

function firstLine(s: string): string {
  const line = s.split("\n").find((l) => l.trim().length > 0) ?? s;
  return line.trim().slice(0, 90);
}

function SQLBody({ sql }: { sql: string }) {
  const [copied, setCopied] = useState(false);
  async function copy() {
    try {
      await navigator.clipboard.writeText(sql);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch { /* noop */ }
  }
  return (
    <div className="relative">
      <pre className="font-mono text-[13px] leading-[1.55] text-ink whitespace-pre-wrap m-0 pr-16 overflow-x-auto">
        {sql}
      </pre>
      <div className="absolute top-0 right-0">
        <button
          type="button"
          onClick={copy}
          className={cn(
            "px-2 py-[3px] border font-mono text-[9.5px] tracking-[0.18em] uppercase transition-colors",
            copied
              ? "border-stamp text-stamp bg-stamp/[0.08]"
              : "border-ink/35 text-brown hover:border-ink hover:text-ink bg-paper",
          )}
        >
          {copied ? "✓ copied" : "copy"}
        </button>
      </div>
    </div>
  );
}

function ResultBody({
  columns, rows, rowCount, truncated, exportName,
}: {
  columns: string[];
  rows: (string|number|null)[][];
  rowCount: number;
  truncated?: boolean;
  exportName?: string;
}) {
  const visible = rows.slice(0, 50);
  return (
    <div>
      <div className="flex items-center justify-between mb-2">
        <div className="font-mono text-[10px] tracking-[0.18em] uppercase text-brown-soft">
          {rowCount} row{rowCount === 1 ? "" : "s"}
        </div>
        <button
          type="button"
          onClick={() => downloadCsv(
            safeFilenameSlug(exportName ?? "result"),
            columns,
            rows,
          )}
          className="px-2 py-[3px] border border-ink/30 text-brown hover:border-ink hover:text-ink bg-paper font-mono text-[9.5px] tracking-[0.18em] uppercase transition-colors"
        >
          ⬇ csv
        </button>
      </div>
      <div className="overflow-x-auto border border-ink/15">
        <table className="w-full font-mono text-[12.5px]">
          <thead>
            <tr className="bg-ink/[0.03] border-b border-ink/15">
              {columns.map((c) => (
                <th key={c} className="px-3 py-2 text-left text-brown font-medium whitespace-nowrap">
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {visible.map((row, i) => (
              <tr key={i} className="border-b border-ink/8 last:border-b-0 hover:bg-ink/[0.025]">
                {row.map((v, j) => (
                  <td key={j} className="px-3 py-1.5 text-ink whitespace-nowrap">
                    {v === null ? <span className="text-brown-soft italic">null</span> : typeof v === "number" ? v.toLocaleString() : String(v)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.length > 50 && (
        <div className="mt-2 font-mono text-[10px] tracking-[0.18em] uppercase text-brown-soft">
          showing first 50 of {rowCount}{truncated ? " · result truncated by server" : ""}
        </div>
      )}
    </div>
  );
}

function AnswerBody({ answer, streaming }: { answer: string; streaming?: boolean }) {
  return (
    <div className="font-sans text-ink">
      <Markdown>{answer}</Markdown>
      {streaming && <span className="ink-cursor" />}
    </div>
  );
}

function ErrorBlock({
  error, explanation, sql,
}: {
  error: string;
  explanation?: string | null;
  sql?: string | null;
}) {
  return (
    <div className="border-l-[3px] border-oxblood pl-4 py-2 bg-oxblood/[0.04]">
      <div className="font-mono text-[10px] tracking-[0.22em] uppercase font-medium text-oxblood mb-2">
        Execution Error
      </div>
      <div className="font-mono text-[12px] text-ink whitespace-pre-wrap mb-3">
        {error}
      </div>
      {explanation && (
        <div className="font-sans text-[14.5px] leading-[1.55] text-ink-soft border-t border-oxblood/20 pt-3">
          {explanation}
        </div>
      )}
      {sql && (
        <details className="mt-3">
          <summary className="font-mono text-[10px] tracking-[0.18em] uppercase text-brown cursor-pointer hover:text-ink">
            show the SQL it tried ↓
          </summary>
          <pre className="mt-2 font-mono text-[12px] text-ink whitespace-pre-wrap m-0 px-3 py-2 border border-ink/15 bg-ink/[0.02]">
            {sql}
          </pre>
        </details>
      )}
    </div>
  );
}

type InputBarProps = {
  value: string;
  onChange: (v: string) => void;
  onKeyDown: (e: React.KeyboardEvent<HTMLTextAreaElement>) => void;
  onSubmit: () => void;
  disabled: boolean;
  streaming: boolean;
  stage?: StreamStage;
};

const ChatInputBar = forwardRef<HTMLTextAreaElement, InputBarProps>(
  function ChatInputBar({ value, onChange, onKeyDown, onSubmit, disabled, streaming, stage }, ref) {
    function autosize(el: HTMLTextAreaElement) {
      el.style.height = "auto";
      el.style.height = Math.min(el.scrollHeight, 200) + "px";
    }
    return (
      <div className="border-t-2 border-ink/15 bg-paper">
        <div className="mx-auto max-w-[860px] px-10 py-4">
          {streaming && (
            <div className="mb-2 font-mono text-[10px] tracking-[0.2em] uppercase text-brown flex items-center gap-2">
              <span className="inline-block w-1.5 h-1.5 rounded-full bg-gold-bright live-dot" />
              {stage ? stageRunningLabel(stage) : "thinking"}
            </div>
          )}
          <div className={cn(
            "flex items-center gap-3 border-2 transition-colors",
            disabled ? "border-ink/15 bg-ink/[0.02]" : "border-ink/30 bg-paper focus-within:border-ink",
          )}>
            <textarea
              ref={ref}
              value={value}
              onChange={(e) => { onChange(e.target.value); autosize(e.currentTarget); }}
              onKeyDown={onKeyDown}
              placeholder={disabled ? "waiting for the response…" : "Ask a question about your data…   (Enter to send · Shift+Enter for newline)"}
              disabled={disabled}
              rows={1}
              className={cn(
                "flex-1 resize-none px-4 py-3 bg-transparent outline-none font-sans text-[15px] leading-[1.45] text-ink placeholder:text-brown-soft",
                disabled && "cursor-not-allowed",
              )}
            />
            <div className="pr-3 flex-shrink-0">
              <button
                type="button"
                onClick={onSubmit}
                disabled={disabled || !value.trim()}
                className={cn(
                  "inline-flex items-center gap-2 px-5 py-[8px] font-mono text-[11px] tracking-[0.2em] uppercase transition-colors",
                  disabled || !value.trim()
                    ? "border-2 border-ink/15 text-brown-soft cursor-not-allowed bg-ink/[0.02]"
                    : "border-2 border-ink bg-ink text-paper hover:bg-oxblood hover:border-oxblood",
                )}
              >
                <span>Send</span>
                <span>→</span>
              </button>
            </div>
          </div>
        </div>
      </div>
    );
  },
);
