import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion, AnimatePresence } from "framer-motion";
import clsx from "clsx";
import {
  listModels, listDatabases, listEvalRuns, getEvalRun,
  startEvalRun, deleteEvalRun, evalPreview,
} from "@/lib/api";
import type {
  EvalRunRequest, EvalRunSummary, ModelInfo, DatabaseSummary,
  AugmentationOptions,
} from "@/lib/types";
import { Dropdown } from "@/components/Dropdown";
import { Pill } from "@/components/ui/Pill";
import { downloadCsv, safeFilenameSlug } from "@/lib/csv";

const cn = clsx;

const FEATURED_MODELS = [
  "a-kore/Arctic-Text2SQL-R1-7B:latest",
  "qwen3:8b",
  "hf.co/mradermacher/OmniSQL-7B-GGUF:Q4_K_M",
  "hf.co/lINoRIl/qwen3-4B-text2sql-gguf-q4km:latest",
];
const FEATURED_DBS = ["california_schools", "card_games", "european_football_2"];

function modelShort(id: string): string {
  if (!id) return "";
  const base = id.split("/").pop() ?? id;
  return base.replace(/-gguf.*$/i, "").replace(/:latest$/, "");
}

function timeAgo(iso: string | null): string {
  if (!iso) return "—";
  const diffMs = Date.now() - new Date(iso).getTime();
  if (diffMs < 0) return "just now";
  const m = Math.round(diffMs / 60_000);
  if (m < 1) return "just now";
  if (m < 60) return `${m}m ago`;
  const h = Math.round(m / 60);
  if (h < 24) return `${h}h ago`;
  const d = Math.round(h / 24);
  return `${d}d ago`;
}

const STATUS_COLORS: Record<EvalRunSummary["status"], string> = {
  queued:    "text-brown bg-ink/[0.04] border-ink/20",
  running:   "text-gold-bright bg-gold-bright/[0.06] border-gold-bright/40",
  complete:  "text-stamp bg-stamp/[0.07] border-stamp/40",
  cancelled: "text-brown bg-ink/[0.04] border-ink/20",
  failed:    "text-oxblood bg-oxblood/[0.06] border-oxblood/40",
};

export default function Eval() {
  const queryClient = useQueryClient();
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);

  const modelsQ = useQuery({ queryKey: ["models"],    queryFn: listModels });
  const dbsQ    = useQuery({ queryKey: ["databases"], queryFn: listDatabases });
  const runsQ   = useQuery({
    queryKey: ["eval-runs"],
    queryFn: () => listEvalRuns(50),
    refetchInterval: 4000,
  });

  const models = (modelsQ.data ?? []).filter((m) => !m.id.toLowerCase().includes("embed"));
  const dbs    = dbsQ.data ?? [];
  const runs   = runsQ.data ?? [];

  const [userDeselected, setUserDeselected] = useState(false);

  useEffect(() => {
    if (userDeselected) return;
    if (!selectedRunId && runs.length > 0) setSelectedRunId(runs[0].id);
  }, [runs.length, selectedRunId, userDeselected]);

  return (
    <div className="relative min-h-screen w-full bg-paper text-ink">
      <EvalHeader />

      <div className="mx-auto max-w-[1400px] px-12 pt-10 pb-16">
        <motion.div
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.4 }}
          className="mb-10"
        >
          <div className="font-mono text-[10px] tracking-[0.28em] uppercase text-oxblood mb-3">
            evaluation
          </div>
          <h1 className="font-serif font-semibold text-[2.6rem] leading-[1.1] tracking-[-0.02em] text-ink max-w-[40rem]">
            Run a benchmark. Watch the score climb live.
          </h1>
          <p className="mt-4 font-sans text-[15px] leading-[1.5] text-brown max-w-[55ch]">
            Configure a run on the left, see the per-question results stream in on the right.
            Nothing leaves your machine.
          </p>
        </motion.div>

        <div className="grid grid-cols-1 lg:grid-cols-[460px_1fr] gap-10">
          <LaunchPanel
            models={models}
            dbs={dbs}
            modelsLoading={modelsQ.isLoading}
            dbsLoading={dbsQ.isLoading}
            onStarted={(run) => {
              queryClient.invalidateQueries({ queryKey: ["eval-runs"] });
              setSelectedRunId(run.id);
              setUserDeselected(false);
            }}
          />
          <div>
            <RunsList
              runs={runs}
              selectedId={selectedRunId}
              onSelect={setSelectedRunId}
              onDeselect={() => { setSelectedRunId(null); setUserDeselected(true); }}
              onDeleted={() => queryClient.invalidateQueries({ queryKey: ["eval-runs"] })}
            />
            {selectedRunId && (
              <RunDetail
                runId={selectedRunId}
                listSnapshot={runs.find((r) => r.id === selectedRunId) ?? null}
              />
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

function EvalHeader() {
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

  return (
    <header className="sticky top-0 z-20 bg-paper border-b-2 border-ink/15">
      <div className="border-b border-ink/10">
        <div className="mx-auto max-w-[1400px] px-12 py-2.5 flex items-center justify-between gap-4">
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
            <span className="text-oxblood font-medium">evaluation</span>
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

      <div className="mx-auto max-w-[1400px] px-12 py-4 flex items-center justify-between gap-6">
        <div className="flex items-center gap-5">
          <Link
            to="/"
            className="inline-flex items-center gap-2 px-3 py-[6px] border border-ink/45 bg-paper text-ink hover:bg-ink hover:text-paper font-mono text-[10px] tracking-[0.18em] uppercase transition-colors"
          >
            <span>←</span>
            <span>Home</span>
          </Link>
          <div>
            <div className="font-sans font-semibold text-[17px] text-ink leading-tight">
              Evaluation Workspace
            </div>
            <div className="mt-1 font-mono text-[10px] tracking-[0.18em] uppercase text-brown">
              BIRD-dev benchmark · text-to-SQL accuracy
            </div>
          </div>
        </div>
      </div>
    </header>
  );
}

function LaunchPanel({
  models, dbs, modelsLoading, dbsLoading, onStarted,
}: {
  models: ModelInfo[];
  dbs: DatabaseSummary[];
  modelsLoading: boolean;
  dbsLoading: boolean;
  onStarted: (run: EvalRunSummary) => void;
}) {
  const [modelId, setModelId] = useState<string | null>(null);
  const [dbId, setDbId]       = useState<string | null>(null);
  const [limit, setLimit]     = useState<string>("20");
  const [useAll, setUseAll]   = useState(false);
  const [difficulty, setDifficulty] = useState<Set<string>>(new Set());
  const [augs, setAugs] = useState<AugmentationOptions>({});
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const startMut = useMutation({
    mutationFn: (req: EvalRunRequest) => startEvalRun(req),
    onSuccess: (run) => { setError(null); onStarted(run); },
    onError: (e) => setError(e instanceof Error ? e.message : "failed to start"),
  });

  const previewQ = useQuery({
    queryKey: ["eval-preview", dbId, Array.from(difficulty).sort().join(",")],
    queryFn: () => evalPreview(
      dbId!,
      difficulty.size > 0 ? Array.from(difficulty).join(",") : undefined,
    ),
    enabled: !!dbId,
    staleTime: 60_000,
  });
  const totalAvailable = previewQ.data?.total ?? null;

  useEffect(() => {
    if (modelId) return;
    const found = FEATURED_MODELS.find((id) => models.some((m) => m.id === id));
    if (found) setModelId(found);
  }, [models, modelId]);

  useEffect(() => {
    if (dbId) return;
    const found = FEATURED_DBS.find((id) => dbs.some((d) => d.id === id));
    if (found) setDbId(found);
  }, [dbs, dbId]);

  const augsCount = Object.entries(augs).filter(
    ([, v]) => v !== undefined && v !== null && v !== false && v !== 0,
  ).length;

  function handleStart() {
    if (!modelId || !dbId) return;
    const req: EvalRunRequest = { model_id: modelId, database_id: dbId };
    if (!useAll) {
      const n = parseInt(limit, 10);
      if (Number.isFinite(n) && n > 0) req.limit = Math.min(n, 2000);
    }
    if (difficulty.size > 0) req.difficulty_filter = Array.from(difficulty).join(",");
    if (augsCount > 0) req.augmentations = augs;
    startMut.mutate(req);
  }

  function toggleDifficulty(d: string) {
    setDifficulty((prev) => {
      const next = new Set(prev);
      if (next.has(d)) next.delete(d); else next.add(d);
      return next;
    });
  }

  function toggleAug<K extends keyof AugmentationOptions>(
    key: K, value: AugmentationOptions[K],
  ) {
    setAugs((prev) => {
      const next = { ...prev };
      if (value === false || value === 0 || value === undefined || value === null) {
        delete next[key];
      } else {
        next[key] = value;
      }
      return next;
    });
  }

  function resetAugs() { setAugs({}); }

  const finalLimit = useAll
    ? (totalAvailable ?? Number(limit))
    : Math.min(Number(limit) || 0, totalAvailable ?? 9999);

  return (
    <div className="border-2 border-ink/15 bg-paper p-6">
      <div className="font-mono text-[10.5px] tracking-[0.24em] uppercase text-oxblood font-medium mb-1">§ launch</div>
      <div className="font-mono text-[10px] tracking-[0.22em] uppercase text-brown-soft mb-6">configure a run</div>

      <FieldLabel>1 — Model</FieldLabel>
      <Dropdown
        value={modelId}
        onChange={setModelId}
        options={models.map((m) => ({
          id: m.id,
          label: modelShort(m.id),
          meta: `${m.size_gb.toFixed(1)} GB · ${m.default_prompt_style.replace(/_/g, "·")}`,
        }))}
        placeholder={modelsLoading ? "loading…" : "pick a model"}
      />

      <div className="h-7" />
      <FieldLabel>2 — BIRD Database</FieldLabel>
      <Dropdown
        value={dbId}
        onChange={(id) => { setDbId(id); }}
        options={dbs.filter((d) => d.type === "bird").map((d) => ({
          id: d.id,
          label: d.name,
          meta: `${d.table_count} tables · ${d.size_mb ? d.size_mb.toFixed(1) + " MB" : "—"}`,
        }))}
        placeholder={dbsLoading ? "loading…" : "pick a BIRD database"}
      />

      <div className="h-7" />
      <FieldLabel>
        3 — Question count
        {totalAvailable != null && (
          <span className="text-brown-soft normal-case tracking-normal ml-2 font-normal">
            · {totalAvailable} available
            {previewQ.data && (
              <span className="text-brown-soft/60 ml-1">
                ({Object.entries(previewQ.data.by_difficulty).map(([k,v]) => `${k} ${v}`).join(" · ")})
              </span>
            )}
          </span>
        )}
      </FieldLabel>
      <div className="flex items-center gap-3">
        <input
          type="number"
          value={limit}
          onChange={(e) => { setLimit(e.target.value); setUseAll(false); }}
          disabled={useAll}
          min={1} max={2000}
          className={cn(
            "flex-1 px-4 py-3 border outline-none font-mono text-[13px] transition-colors",
            useAll
              ? "border-ink/15 bg-ink/[0.025] text-brown-soft cursor-not-allowed"
              : "border-ink/30 focus:border-ink text-ink bg-paper",
          )}
          placeholder="e.g. 20"
        />
        <button
          type="button"
          onClick={() => setUseAll((s) => !s)}
          disabled={totalAvailable == null}
          className={cn(
            "px-3 py-[10px] border-2 font-mono text-[10px] tracking-[0.2em] uppercase transition-colors flex-shrink-0",
            useAll
              ? "border-oxblood bg-oxblood text-paper"
              : "border-ink/45 bg-paper text-ink hover:bg-ink hover:text-paper",
            totalAvailable == null && "opacity-40 cursor-not-allowed",
          )}
        >
          {useAll ? `✓ all ${totalAvailable ?? ""}` : "use all"}
        </button>
      </div>
      {!useAll && totalAvailable != null && Number(limit) > totalAvailable && (
        <div className="mt-2 font-mono text-[10px] text-oxblood">
          · only {totalAvailable} questions available · will stop at {totalAvailable}
        </div>
      )}

      <div className="h-7" />
      <FieldLabel>4 — Difficulty <span className="text-brown-soft font-normal normal-case tracking-normal">· optional</span></FieldLabel>
      <div className="flex flex-wrap gap-2">
        {["simple", "moderate", "challenging"].map((d) => (
          <button
            key={d}
            type="button"
            onClick={() => toggleDifficulty(d)}
            className={cn(
              "px-3 py-[6px] border-2 font-mono text-[10px] tracking-[0.18em] uppercase transition-colors",
              difficulty.has(d)
                ? "border-oxblood bg-oxblood text-paper"
                : "border-ink/30 text-brown bg-paper hover:border-ink hover:text-ink",
            )}
          >
            {d}
          </button>
        ))}
      </div>

      <div className="h-8" />
      <button
        type="button"
        onClick={() => setShowAdvanced((s) => !s)}
        className={cn(
          "w-full inline-flex items-center justify-between gap-2 px-4 py-[8px] border font-mono text-[10px] tracking-[0.2em] uppercase transition-colors",
          augsCount > 0
            ? "border-oxblood/70 text-oxblood bg-oxblood/[0.04] hover:bg-oxblood hover:text-paper"
            : "border-ink/35 text-ink-soft bg-ink/[0.02] hover:border-ink hover:text-ink",
        )}
      >
        <span className="flex items-center gap-2">
          <span>{showAdvanced ? "▴" : "▾"}</span>
          <span>5 — Inference options</span>
        </span>
        {augsCount > 0 && <span className="font-bold">{augsCount} on</span>}
      </button>

      <AnimatePresence>
        {showAdvanced && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: "auto" }}
            exit={{ opacity: 0, height: 0 }}
            transition={{ duration: 0.2 }}
            className="overflow-hidden"
          >
            <div className="pt-4 space-y-1">
              <AugCheckbox
                label="sql-repair"
                hint="patch SQL syntax mistakes before running"
                active={!!augs.sql_repair}
                onChange={(v) => toggleAug("sql_repair", v)}
              />
              <AugCheckbox
                label="self-correct"
                hint="retry once if the SQL fails"
                active={!!augs.self_correct}
                onChange={(v) => toggleAug("self_correct", v)}
              />
              <AugNumeric
                label="few-shot"
                hint="k similar examples from BIRD train"
                paramName="k"
                value={augs.few_shot_k ?? 0}
                min={0} max={8} threshold={1}
                onChange={(v) => toggleAug("few_shot_k", v)}
              />
              <AugCheckbox
                label="schema-link"
                hint="LLM pre-filters columns"
                active={!!augs.schema_link_model}
                onChange={(v) =>
                  toggleAug("schema_link_model", v ? (modelId ?? null) : null)
                }
              />
              <AugNumeric
                label="major-voting"
                hint="vote across n samples at T=1.0"
                paramName="n"
                value={augs.n_samples ?? 1}
                min={1} max={8} threshold={2}
                onChange={(v) => toggleAug("n_samples", v > 1 ? v : 1)}
              />
              {augsCount > 0 && (
                <div className="pt-2">
                  <Pill onClick={resetAugs} size="xs" leadingIcon={<span>↺</span>}>
                    reset to baseline
                  </Pill>
                </div>
              )}
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      <div className="mt-8 pt-6 border-t-2 border-ink/15">
        <button
          type="button"
          onClick={handleStart}
          disabled={!modelId || !dbId || startMut.isPending}
          className={cn(
            "w-full inline-flex items-center justify-center gap-3 px-4 py-3 border-2 font-mono text-[12px] tracking-[0.22em] uppercase transition-colors",
            !modelId || !dbId || startMut.isPending
              ? "border-ink/20 text-brown-soft cursor-not-allowed bg-ink/[0.02]"
              : "border-ink bg-ink text-paper hover:bg-oxblood hover:border-oxblood",
          )}
        >
          <span>{startMut.isPending ? "queuing…" : "Start Evaluation"}</span>
          <span>→</span>
        </button>
        {modelId && dbId && (
          <div className="mt-3 font-mono text-[10px] tracking-[0.18em] uppercase text-brown-soft text-center">
            {modelShort(modelId)} · {dbId} · {finalLimit || "?"} question{finalLimit === 1 ? "" : "s"}
            {augsCount > 0 && ` · ${augsCount} option${augsCount === 1 ? "" : "s"}`}
          </div>
        )}
        {error && (
          <div className="mt-3 font-mono text-[11px] text-oxblood">· {error}</div>
        )}
      </div>
    </div>
  );
}

function FieldLabel({ children }: { children: React.ReactNode }) {
  return (
    <div className="font-mono text-[10.5px] tracking-[0.22em] uppercase text-ink font-medium mb-2">
      {children}
    </div>
  );
}

function AugCheckbox({
  label, hint, active, onChange,
}: {
  label: string; hint: string;
  active: boolean; onChange: (v: boolean) => void;
}) {
  return (
    <button
      type="button"
      onClick={() => onChange(!active)}
      className={cn(
        "w-full flex items-center gap-3 px-2 py-2 border-b border-ink/8 last:border-b-0 transition-colors text-left",
        active ? "bg-oxblood/[0.04]" : "hover:bg-ink/[0.02]",
      )}
    >
      <CheckBox active={active} />
      <span className="font-mono text-[11.5px] text-ink min-w-[105px]">{label}</span>
      <span className="font-mono text-[10.5px] text-brown flex-1">{hint}</span>
    </button>
  );
}

function AugNumeric({
  label, hint, paramName, value, min, max, threshold, onChange,
}: {
  label: string; hint: string; paramName: string;
  value: number; min: number; max: number; threshold: number;
  onChange: (v: number) => void;
}) {
  const active = value >= threshold;
  function toggle() { onChange(active ? min : Math.max(threshold, min + 1)); }
  return (
    <div className={cn(
      "w-full flex items-center gap-3 px-2 py-2 border-b border-ink/8 last:border-b-0 transition-colors",
      active ? "bg-oxblood/[0.04]" : "hover:bg-ink/[0.02]",
    )}>
      <button type="button" onClick={toggle}>
        <CheckBox active={active} />
      </button>
      <button type="button" onClick={toggle} className="font-mono text-[11.5px] text-ink min-w-[105px] text-left">
        {label}
      </button>
      <span className="font-mono text-[10.5px] text-brown flex-1">{hint}</span>
      {active && (
        <span className="flex items-center gap-1 font-mono text-[11px]">
          <span className="text-brown-soft">{paramName}=</span>
          <Stepper value={value} min={Math.max(threshold, min)} max={max} onChange={onChange} />
        </span>
      )}
    </div>
  );
}

function CheckBox({ active }: { active: boolean }) {
  return (
    <div className={cn(
      "w-4 h-4 border-2 flex items-center justify-center flex-shrink-0 transition-colors",
      active ? "border-oxblood bg-oxblood" : "border-ink/40",
    )}>
      {active && (
        <svg viewBox="0 0 16 16" className="w-3 h-3 text-paper" fill="none" stroke="currentColor" strokeWidth="3">
          <path d="M3 8 L7 12 L13 4" />
        </svg>
      )}
    </div>
  );
}

function Stepper({
  value, min, max, onChange,
}: {
  value: number; min: number; max: number; onChange: (v: number) => void;
}) {
  return (
    <div className="inline-flex items-center border border-ink/30 select-none">
      <button type="button"
        onClick={() => onChange(Math.max(min, value - 1))}
        className="px-1.5 py-0 text-ink hover:bg-ink/10 transition-colors disabled:opacity-30"
        disabled={value <= min}
      >−</button>
      <span className="px-2 py-0 font-mono text-[11px] tabular-nums border-x border-ink/30 min-w-[1.5ch] text-center">
        {value}
      </span>
      <button type="button"
        onClick={() => onChange(Math.min(max, value + 1))}
        className="px-1.5 py-0 text-ink hover:bg-ink/10 transition-colors disabled:opacity-30"
        disabled={value >= max}
      >+</button>
    </div>
  );
}

function RunsList({
  runs, selectedId, onSelect, onDeselect, onDeleted,
}: {
  runs: EvalRunSummary[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  onDeselect: () => void;
  onDeleted: () => void;
}) {
  return (
    <div className="mb-8">
      <div className="flex items-baseline justify-between border-b border-ink/15 pb-3 mb-4 gap-6">
        <div className="flex items-baseline gap-4">
          <span className="font-mono text-[10.5px] tracking-[0.24em] uppercase font-medium text-oxblood">§</span>
          <span className="font-mono text-[10.5px] tracking-[0.24em] uppercase text-ink">runs · history</span>
        </div>
        <div className="flex items-center gap-3">
          {selectedId && (
            <button
              type="button"
              onClick={onDeselect}
              className="px-2 py-[2px] border border-ink/35 text-brown hover:border-ink hover:text-ink bg-paper font-mono text-[9px] tracking-[0.18em] uppercase transition-colors"
            >
              × deselect
            </button>
          )}
          <span className="font-mono text-[10px] tracking-[0.22em] uppercase text-brown-soft">{runs.length} on record</span>
        </div>
      </div>
      {runs.length === 0 && (
        <div className="border border-dashed border-ink/20 p-5 font-mono text-[11px] text-brown italic">
          · no runs yet · launch one on the left
        </div>
      )}
      <div className="max-h-[320px] overflow-y-auto space-y-2 pr-1">
        <AnimatePresence initial={false}>
          {runs.map((r) => (
            <RunCard
              key={r.id}
              run={r}
              selected={r.id === selectedId}
              onClick={() => onSelect(r.id)}
              onDeleted={onDeleted}
            />
          ))}
        </AnimatePresence>
      </div>
    </div>
  );
}

function RunCard({
  run, selected, onClick, onDeleted,
}: {
  run: EvalRunSummary; selected: boolean;
  onClick: () => void; onDeleted: () => void;
}) {
  const [confirming, setConfirming] = useState(false);
  const delMut = useMutation({
    mutationFn: () => deleteEvalRun(run.id),
    onSuccess: () => { setConfirming(false); onDeleted(); },
  });

  function startDel(e: React.MouseEvent) {
    e.stopPropagation();
    if (!confirming) {
      setConfirming(true);
      setTimeout(() => setConfirming(false), 3000);
    } else { delMut.mutate(); }
  }

  const pct = run.accuracy ?? 0;
  const cur = run.current_question ?? 0;
  const tot = run.total_questions ?? 0;
  const progress = tot > 0 ? Math.min(100, (cur / tot) * 100) : 0;

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, scale: 0.97 }}
      transition={{ duration: 0.25 }}
    >
      <button
        type="button"
        onClick={onClick}
        className={cn(
          "w-full text-left p-4 border-2 transition-colors relative",
          selected
            ? "border-oxblood bg-oxblood/[0.03]"
            : "border-ink/15 hover:border-ink/40 hover:bg-ink/[0.02]",
        )}
      >
        <div className="flex items-center justify-between gap-4 mb-2">
          <div className="flex items-center gap-3 min-w-0">
            <span className={cn(
              "px-2 py-[2px] font-mono text-[9px] tracking-[0.2em] uppercase border",
              STATUS_COLORS[run.status],
            )}>
              {run.status}
            </span>
            <span className="font-mono text-[12px] text-ink truncate">
              {modelShort(run.model_id)} · {run.database_id}
            </span>
          </div>
          <div className="flex items-center gap-2 flex-shrink-0">
            <span className="font-mono text-[11px] text-brown-soft">{timeAgo(run.started_at)}</span>
            <div onClick={(e) => e.stopPropagation()}>
              {confirming ? (
                <>
                  <button
                    type="button" onClick={startDel}
                    className="px-2 py-[2px] border-2 border-oxblood bg-oxblood text-paper font-mono text-[9px] tracking-[0.18em] uppercase hover:bg-oxblood/85"
                  >✓ confirm</button>
                  <button
                    type="button" onClick={(e) => { e.stopPropagation(); setConfirming(false); }}
                    className="ml-1 px-2 py-[2px] border border-ink/40 bg-paper text-ink-soft hover:border-ink hover:text-ink font-mono text-[9px] tracking-[0.18em] uppercase"
                  >cancel</button>
                </>
              ) : (
                <button
                  type="button" onClick={startDel} aria-label="delete run"
                  className="w-6 h-6 flex items-center justify-center border border-ink/35 bg-paper hover:border-oxblood hover:text-oxblood text-brown text-[12px] transition-colors"
                >×</button>
              )}
            </div>
          </div>
        </div>

        <div className="flex items-baseline gap-3 font-mono text-[10.5px] text-brown-soft">
          <span>{cur} / {tot} questions</span>
          {run.correct != null && (
            <>
              <span className="text-brown-soft/40">·</span>
              <span className="text-ink">{run.correct} correct</span>
            </>
          )}
          {pct > 0 && (
            <>
              <span className="text-brown-soft/40">·</span>
              <span className={cn(
                pct >= 60 ? "text-stamp" : pct >= 40 ? "text-gold-bright" : "text-oxblood",
              )}>
                {pct.toFixed(1)}% accuracy
              </span>
            </>
          )}
        </div>

        <div className="mt-2 h-px bg-ink/10 relative overflow-hidden">
          <motion.div
            className={cn(
              "absolute inset-y-0 left-0",
              run.status === "complete" ? "bg-stamp"
              : run.status === "failed"  ? "bg-oxblood"
                                         : "bg-gold-bright",
            )}
            animate={{ width: `${progress}%` }}
            transition={{ duration: 0.4 }}
          />
        </div>
      </button>
    </motion.div>
  );
}

function RunDetail({
  runId, listSnapshot,
}: {
  runId: string;
  listSnapshot: EvalRunSummary | null;
}) {
  const isLive = listSnapshot?.status === "running" || listSnapshot?.status === "queued";
  const { data: detail } = useQuery({
    queryKey: ["eval-run", runId],
    queryFn: () => getEvalRun(runId),
    refetchInterval: isLive ? 2500 : false,
  });

  if (!detail) {
    return (
      <div className="border-2 border-ink/15 p-6 font-mono text-[11px] text-brown">
        loading run…
      </div>
    );
  }

  return (
    <div className="border-2 border-ink/15 p-6">
      <div className="flex items-baseline justify-between border-b border-ink/15 pb-3 mb-5">
        <span className="font-mono text-[10.5px] tracking-[0.24em] uppercase font-medium text-ink">
          run · detail
        </span>
        <span className={cn(
          "px-2 py-[2px] font-mono text-[9px] tracking-[0.2em] uppercase border",
          STATUS_COLORS[detail.status],
        )}>
          {detail.status}
        </span>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
        <StatBox label="accuracy"   value={detail.accuracy != null ? `${detail.accuracy.toFixed(1)}%` : "—"} accent />
        <StatBox label="correct"    value={`${detail.correct ?? 0} / ${detail.total_questions ?? 0}`} />
        <StatBox label="avg time"   value={detail.avg_time_s != null ? `${detail.avg_time_s.toFixed(2)}s` : "—"} />
        <StatBox label="errors"     value={`${detail.errors ?? 0}`} />
      </div>

      {detail.difficulty_breakdown && (
        <div className="mb-6">
          <div className="font-mono text-[10px] tracking-[0.22em] uppercase text-brown-soft mb-2">
            by difficulty
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            {Object.entries(detail.difficulty_breakdown).map(([d, s]) => (
              <DifficultyBar key={d} label={d} stats={s} />
            ))}
          </div>
        </div>
      )}

      {detail.per_question && detail.per_question.length > 0 && (
        <div>
          <div className="flex items-center justify-between mb-2">
            <div className="font-mono text-[10px] tracking-[0.22em] uppercase text-brown-soft">
              per-question · {detail.per_question.length} rows · click any row for details
            </div>
            <button
              type="button"
              onClick={(e) => {
                e.preventDefault();
                e.stopPropagation();
                if (!detail.per_question || detail.per_question.length === 0) {
                  console.warn("No per_question data to export");
                  return;
                }
                console.log(`Exporting ${detail.per_question.length} rows as CSV...`);
                const rows = detail.per_question.map((q) => [
                  q.question_id ?? "",
                  q.difficulty ?? "",
                  q.question ?? "",
                  q.gold_sql ?? "",
                  q.pred_sql ?? "",
                  q.correct ? "true" : "false",
                  q.elapsed_s ?? 0,
                  q.error ?? "",
                ]);
                downloadCsv(
                  `eval_${safeFilenameSlug(modelShort(detail.model_id))}_${safeFilenameSlug(detail.database_id)}_${detail.id.slice(0, 8)}`,
                  ["question_id", "difficulty", "question", "gold_sql", "pred_sql", "correct", "elapsed_s", "error"],
                  rows,
                );
              }}
              className="px-3 py-[4px] border border-ink/35 text-brown hover:border-ink hover:text-ink bg-paper font-mono text-[9.5px] tracking-[0.18em] uppercase transition-colors"
            >
              ⬇ export csv
            </button>
          </div>
          <div className="border-2 border-ink/15 overflow-x-auto max-h-[480px] overflow-y-auto">
            <table className="w-full font-mono text-[12px]">
              <thead className="bg-ink/[0.03] sticky top-0 z-10">
                <tr>
                  <Th>#</Th>
                  <Th>diff</Th>
                  <Th className="min-w-[14rem] max-w-[28rem]">question</Th>
                  <Th className="min-w-[16rem] max-w-[34rem]">generated sql</Th>
                  <Th>time</Th>
                  <Th>result</Th>
                </tr>
              </thead>
              <tbody>
                {detail.per_question.map((q) => (
                  <PerQuestionRow key={q.question_id} q={q} />
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {!detail.per_question && detail.status === "running" && (
        <div className="font-mono text-[11px] text-brown italic">
          · per-question results will appear when the run completes ·
        </div>
      )}
    </div>
  );
}

function PerQuestionRow({ q }: {
  q: {
    question_id: number;
    difficulty: string;
    question: string;
    gold_sql: string;
    pred_sql: string;
    correct: boolean;
    error: string | null;
    elapsed_s: number;
  };
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <tr
        onClick={() => setOpen((s) => !s)}
        className={cn(
          "border-t border-ink/10 cursor-pointer transition-colors",
          open ? "bg-ink/[0.04]" : "hover:bg-ink/[0.02]",
        )}
      >
        <td className="px-3 py-2 whitespace-nowrap font-mono text-brown-soft align-top">{q.question_id}</td>
        <td className="px-3 py-2 whitespace-nowrap text-brown-soft align-top">{q.difficulty}</td>
        <td className="px-3 py-2 align-top">
          <span className="block text-ink-soft whitespace-normal leading-[1.45] max-w-[28rem]">
            {q.question}
          </span>
        </td>
        <td className="px-3 py-2 align-top">
          {q.pred_sql ? (
            <pre className={cn(
              "m-0 font-mono whitespace-pre-wrap break-words leading-[1.4] max-w-[34rem] max-h-[5em] overflow-hidden",
              q.correct ? "text-ink" : "text-ink-soft",
            )}>
              {q.pred_sql.trim()}
            </pre>
          ) : (
            <span className="italic text-brown">(empty)</span>
          )}
        </td>
        <td className="px-3 py-2 whitespace-nowrap text-brown align-top">{q.elapsed_s.toFixed(2)}s</td>
        <td className="px-3 py-2 whitespace-nowrap align-top">
          {q.correct
            ? <span className="text-stamp font-medium">✓ correct</span>
            : <span className="text-oxblood font-medium">× wrong</span>}
        </td>
      </tr>
      <AnimatePresence>
        {open && (
          <tr className="border-t border-ink/10">
            <td colSpan={6} className="px-4 py-4 bg-ink/[0.02]">
              <motion.div
                initial={{ opacity: 0, y: -4 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.18 }}
                className="space-y-4"
              >
                <div>
                  <div className="font-mono text-[9.5px] tracking-[0.22em] uppercase text-brown mb-1.5">
                    Full Question
                  </div>
                  <div className="font-sans text-[14px] leading-[1.5] text-ink">
                    {q.question}
                  </div>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div>
                    <div className="font-mono text-[9.5px] tracking-[0.22em] uppercase text-stamp mb-1.5">
                      Gold SQL · expected
                    </div>
                    <pre className="font-mono text-[11.5px] leading-[1.5] text-ink whitespace-pre-wrap m-0 px-3 py-2 border border-stamp/25 bg-stamp/[0.03] overflow-x-auto">
                      {q.gold_sql}
                    </pre>
                  </div>
                  <div>
                    <div className={cn(
                      "font-mono text-[9.5px] tracking-[0.22em] uppercase mb-1.5",
                      q.correct ? "text-stamp" : "text-oxblood",
                    )}>
                      Predicted SQL · {q.correct ? "matched" : "did not match"}
                    </div>
                    <pre className={cn(
                      "font-mono text-[11.5px] leading-[1.5] text-ink whitespace-pre-wrap m-0 px-3 py-2 border overflow-x-auto",
                      q.correct ? "border-stamp/25 bg-stamp/[0.03]" : "border-oxblood/30 bg-oxblood/[0.04]",
                    )}>
                      {q.pred_sql || <span className="text-brown italic">(empty)</span>}
                    </pre>
                  </div>
                </div>

                {q.error && (
                  <div>
                    <div className="font-mono text-[9.5px] tracking-[0.22em] uppercase text-oxblood mb-1.5">
                      Error
                    </div>
                    <pre className="font-mono text-[11.5px] leading-[1.5] text-ink whitespace-pre-wrap m-0 px-3 py-2 border border-oxblood/30 bg-oxblood/[0.05]">
                      {q.error}
                    </pre>
                  </div>
                )}
              </motion.div>
            </td>
          </tr>
        )}
      </AnimatePresence>
    </>
  );
}

function StatBox({
  label, value, accent,
}: {
  label: string; value: string; accent?: boolean;
}) {
  return (
    <div className="border-2 border-ink/15 px-4 py-3 bg-ink/[0.015]">
      <div className="font-mono text-[9.5px] tracking-[0.22em] uppercase text-brown-soft mb-1">{label}</div>
      <div className={cn(
        "font-mono text-[20px]",
        accent ? "text-oxblood font-bold" : "text-ink",
      )}>
        {value}
      </div>
    </div>
  );
}

function DifficultyBar({ label, stats }: { label: string; stats: { correct: number; total: number; pct: number } }) {
  const pct = stats.pct;
  return (
    <div className="border border-ink/15 p-3">
      <div className="flex items-baseline justify-between mb-2">
        <span className="font-mono text-[10px] tracking-[0.18em] uppercase text-brown">{label}</span>
        <span className={cn(
          "font-mono text-[11px] font-medium",
          pct >= 60 ? "text-stamp" : pct >= 40 ? "text-gold-bright" : "text-oxblood",
        )}>
          {pct.toFixed(0)}%
        </span>
      </div>
      <div className="h-px bg-ink/10 relative overflow-hidden mb-1">
        <div
          className={cn(
            "absolute inset-y-0 left-0",
            pct >= 60 ? "bg-stamp" : pct >= 40 ? "bg-gold-bright" : "bg-oxblood",
          )}
          style={{ width: `${pct}%` }}
        />
      </div>
      <div className="font-mono text-[10px] text-brown-soft">{stats.correct} / {stats.total}</div>
    </div>
  );
}

function Th({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <th className={cn(
      "px-3 py-2 text-left text-brown font-medium text-[10px] tracking-[0.18em] uppercase border-b border-ink/15",
      className,
    )}>
      {children}
    </th>
  );
}
