import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery, useMutation } from "@tanstack/react-query";
import { motion, AnimatePresence } from "framer-motion";
import clsx from "clsx";
import { listModels, listDatabases, createSession } from "@/lib/api";
import type { AugmentationOptions, SessionCreate } from "@/lib/types";
import { Dropdown } from "@/components/Dropdown";
import { UploadPanel } from "@/components/UploadPanel";
import { RecentSessions } from "@/components/RecentSessions";
import {
  FEATURED_MODELS, FEATURED_DBS, modelShort, displayNameFor,
  StepIndicator, ModelCard, MissingModelCard, DatabaseCard,
  UserUploadCard, AugChip, AugNumeric, CardSkeletonGrid, ErrorRow,
} from "./SetupWidgets";

const cn = clsx;

export default function Setup() {
  const navigate = useNavigate();
  const [selectedModel, setSelectedModel] = useState<string | null>(null);
  const [selectedDb, setSelectedDb] = useState<string | null>(null);
  const [sessionName, setSessionName] = useState("");
  const [augs, setAugs] = useState<AugmentationOptions>({});
  const [showAdvanced, setShowAdvanced] = useState(false);

  const modelsQ = useQuery({ queryKey: ["models"], queryFn: listModels });
  const dbsQ = useQuery({ queryKey: ["databases"], queryFn: listDatabases });
  const createMut = useMutation({
    mutationFn: (req: SessionCreate) => createSession(req),
    onSuccess: (s) => navigate(`/chat/${s.id}`),
  });

  const allModels = useMemo(
    () => (modelsQ.data ?? []).filter((m) => !m.id.toLowerCase().includes("embed")),
    [modelsQ.data],
  );
  const allDbs = dbsQ.data ?? [];

  const installedFeatured = FEATURED_MODELS.filter((f) => allModels.some((m) => m.id === f.id));
  const installedFeaturedDbs = FEATURED_DBS.filter((f) => allDbs.some((d) => d.id === f.id));
  const featuredModelIds = new Set(FEATURED_MODELS.map((f) => f.id));
  const otherModels = allModels.filter((m) => !featuredModelIds.has(m.id));
  const featuredDbIds = new Set(FEATURED_DBS.map((f) => f.id));
  const otherDbs = allDbs.filter((d) => !featuredDbIds.has(d.id));
  const selectedIsFeaturedModel = !!selectedModel && featuredModelIds.has(selectedModel);
  const selectedIsFeaturedDb = !!selectedDb && featuredDbIds.has(selectedDb);
  const selectedDbObj = allDbs.find((d) => d.id === selectedDb) || null;

  useEffect(() => {
    if (!selectedModel && installedFeatured.length === 1) setSelectedModel(installedFeatured[0].id);
  }, [installedFeatured.length, selectedModel]);
  useEffect(() => {
    if (!selectedDb && installedFeaturedDbs.length === 1) setSelectedDb(installedFeaturedDbs[0].id);
  }, [installedFeaturedDbs.length, selectedDb]);

  const augsCount = Object.entries(augs).filter(([, v]) => v !== undefined && v !== null && v !== false && v !== 0).length;
  const canStart = Boolean(selectedModel && selectedDb && sessionName.trim()) && !createMut.isPending;
  const step = !selectedModel ? 0 : !selectedDb ? 1 : 2;

  function pickModel(id: string) { setSelectedModel(id); }
  function pickDb(id: string) { setSelectedDb(id); }
  function goBack() {
    if (step === 2) setSelectedDb(null);
    else if (step === 1) setSelectedModel(null);
  }
  function toggleAug<K extends keyof AugmentationOptions>(key: K, value: AugmentationOptions[K]) {
    setAugs((prev) => {
      const next = { ...prev };
      if (value === false || value === 0 || value === undefined || value === null) delete next[key];
      else next[key] = value;
      return next;
    });
  }
  function handleStart() {
    if (!selectedModel || !selectedDb || !sessionName.trim()) return;
    const payload: SessionCreate = { model_id: selectedModel, database_id: selectedDb, name: sessionName.trim() };
    if (augsCount > 0) payload.augmentations = augs;
    createMut.mutate(payload);
  }

  const ollamaStatus = modelsQ.isLoading ? "ollama · loading" : modelsQ.isError ? "ollama · offline" : "ollama · ready";

  return (
    <main className="relative min-h-screen w-full bg-paper text-ink paper-texture">
      <div className="press-scan" />

      {/* ── Original Header ── */}
      <header className="sticky top-0 left-0 right-0 z-20 bg-paper/95 backdrop-blur-sm border-b border-ink/15">
        <div className="border-b border-ink/10">
          <div className="mx-auto max-w-[1180px] px-14 py-2.5 flex items-center justify-between gap-4">
            <Link to="/" className="group inline-flex items-baseline gap-3 font-serif font-bold text-[20px] text-oxblood hover:text-ink transition-colors">
              <span>Inkling</span>
              <span className="font-mono text-[9.5px] tracking-[0.26em] uppercase text-brown-soft group-hover:text-brown transition-colors">· v0.1 · local</span>
            </Link>
            <div className="flex items-center gap-6 font-mono text-[9.5px] tracking-[0.24em] uppercase">
              <span className="text-oxblood font-medium">setup</span>
              <Link to="/eval" className="text-brown hover:text-ink transition-colors">evaluation</Link>
              <span className="flex items-center gap-2 text-brown-soft">
                <span className={cn("inline-block w-1.5 h-1.5 rounded-full live-dot", modelsQ.isError ? "bg-oxblood" : "bg-stamp")} />
                {ollamaStatus}
              </span>
            </div>
          </div>
        </div>
        <div className="mx-auto max-w-[1180px] px-14 py-4 flex items-center justify-between">
          <div className="flex items-center gap-5">
            {step > 0 ? (
              <button type="button" onClick={goBack}
                className="inline-flex items-center gap-2 px-3 py-[6px] border border-ink/45 bg-paper text-ink hover:bg-ink hover:text-paper font-mono text-[10px] tracking-[0.18em] uppercase transition-colors">
                <span>←</span><span>Back</span>
              </button>
            ) : (
              <Link to="/"
                className="inline-flex items-center gap-2 px-3 py-[6px] border border-ink/45 bg-paper text-ink hover:bg-ink hover:text-paper font-mono text-[10px] tracking-[0.18em] uppercase transition-colors">
                <span>←</span><span>Home</span>
              </Link>
            )}
            <div>
              <div className="font-sans font-semibold text-[17px] text-ink leading-tight">Configure a Workspace</div>
              <div className="mt-1 font-mono text-[10px] tracking-[0.18em] uppercase text-brown">pick a model · a database · go</div>
            </div>
          </div>
        </div>
      </header>

      {/* ── Page Content ── */}
      <div className="relative z-10 mx-auto max-w-[1180px] px-14 pt-10 pb-16">

        {/* Step Indicator */}
        <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.4 }} className="mb-8">
          <StepIndicator current={step} />
        </motion.div>

        {/* Title */}
        <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5 }} className="mb-10">
          <div className="font-mono text-[10px] tracking-[0.28em] uppercase text-oxblood mb-3">new workspace</div>
          <AnimatePresence mode="wait">
            <motion.div key={step} initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.3 }}>
              <h1 className="font-serif font-semibold text-[2.4rem] leading-[1.1] tracking-[-0.02em] text-ink max-w-[34rem]">
                {step === 0 ? "Pick your model." : step === 1 ? "Choose a database." : "Review & launch."}
              </h1>
              <p className="mt-3 font-sans text-[14px] leading-[1.55] text-brown max-w-[52ch]">
                {step === 0 ? "Select an LLM for SQL generation. Recommended models are shown first."
                : step === 1 ? "Which database do you want to query? Upload your own or pick a built-in."
                : "Tweak inference options, name the session, and hit start."}
              </p>
            </motion.div>
          </AnimatePresence>
        </motion.div>

        <RecentSessions />

        {/* ── Steps ── */}
        <AnimatePresence mode="wait">

          {/* STEP 0: Models — cards on top, dropdown below */}
          {step === 0 && (
            <motion.section key="s0" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} transition={{ duration: 0.35 }} className="mb-14">
              <SectionHeader number="01" label="model" meta={
                modelsQ.isLoading ? "loading" : modelsQ.isError ? "ollama unreachable"
                : `${installedFeatured.length} of ${FEATURED_MODELS.length} recommended installed`
              } />
              {modelsQ.isLoading && <CardSkeletonGrid />}
              {modelsQ.isError && (
                <ErrorRow onRetry={() => modelsQ.refetch()}>
                  Couldn't reach Ollama at <span className="font-mono text-ink">localhost:11434</span>. Make sure it's running.
                </ErrorRow>
              )}
              {!modelsQ.isLoading && !modelsQ.isError && (
                <div className="flex gap-8 items-start">
                  {/* Left: featured model cards */}
                  <div className="flex-1 min-w-0">
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                      {FEATURED_MODELS.map((f) => {
                        const inst = allModels.find((m) => m.id === f.id);
                        return inst
                          ? <ModelCard key={f.id} featured={f} model={inst} selected={selectedModel === f.id} onSelect={() => pickModel(f.id)} />
                          : <MissingModelCard key={f.id} featured={f} />;
                      })}
                    </div>
                  </div>
                  {/* Right: other models dropdown */}
                  {otherModels.length > 0 && (
                    <div className="w-[280px] flex-shrink-0">
                      <div className="font-mono text-[10px] tracking-[0.22em] uppercase text-brown-soft mb-2">
                        or pick another · {otherModels.length} more
                      </div>
                      <Dropdown value={selectedIsFeaturedModel ? null : selectedModel} onChange={pickModel}
                        options={otherModels.map((m) => ({ id: m.id, label: modelShort(m), meta: `${m.size_gb.toFixed(1)} GB · ${m.default_prompt_style.replace(/_/g, "·")}` }))}
                        placeholder="select another model" />
                    </div>
                  )}
                </div>
              )}
            </motion.section>
          )}

          {/* STEP 1: Databases — cards + dropdown side by side */}
          {step === 1 && (
            <motion.section key="s1" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} transition={{ duration: 0.35 }} className="mb-14">
              <SectionHeader number="02" label="database" meta={
                dbsQ.isLoading ? "loading" : dbsQ.isError ? "backend offline" : `${allDbs.length} available`
              } />

              {/* Show current model selection */}
              <div className="mb-5 flex items-center gap-2 font-mono text-[10px] tracking-[0.16em] uppercase text-brown-soft">
                <span className="text-stamp">✓</span>
                <span>model: {displayNameFor(selectedModel!, allModels)}</span>
              </div>

              {dbsQ.isLoading && <CardSkeletonGrid count={3} />}
              {dbsQ.isError && <ErrorRow onRetry={() => dbsQ.refetch()}>Couldn't reach the backend on port 8000.</ErrorRow>}
              {!dbsQ.isLoading && !dbsQ.isError && (
                <div className="flex gap-8 items-start">
                  {/* Left: featured + user upload cards */}
                  <div className="flex-1 min-w-0">
                    {installedFeaturedDbs.length > 0 && (
                      <div className="grid grid-cols-1 md:grid-cols-3 gap-3 mb-5">
                        {FEATURED_DBS.map((f) => {
                          const found = allDbs.find((d) => d.id === f.id);
                          if (!found) return null;
                          return <DatabaseCard key={f.id} featured={f} db={found} selected={selectedDb === f.id} onSelect={() => pickDb(f.id)} />;
                        })}
                      </div>
                    )}
                    {allDbs.filter((d) => d.type === "user").length > 0 && (
                      <div className="mb-5">
                        <div className="font-mono text-[10px] tracking-[0.22em] uppercase text-brown-soft mb-2">your uploads</div>
                        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                          {allDbs.filter((d) => d.type === "user").map((d) => (
                            <UserUploadCard key={d.id} db={d} selected={selectedDb === d.id} onSelect={() => pickDb(d.id)}
                              onDeleted={() => { if (selectedDb === d.id) setSelectedDb(null); }} />
                          ))}
                        </div>
                      </div>
                    )}
                    <UploadPanel onUploaded={(db) => pickDb(db.id)} />
                  </div>
                  {/* Right: other DBs dropdown */}
                  {otherDbs.filter((d) => d.type === "bird").length > 0 && (
                    <div className="w-[280px] flex-shrink-0">
                      <div className="font-mono text-[10px] tracking-[0.22em] uppercase text-brown-soft mb-2">
                        or pick another · {otherDbs.filter((d) => d.type === "bird").length} more
                      </div>
                      <Dropdown
                        value={selectedIsFeaturedDb || (selectedDbObj && selectedDbObj.type === "user") ? null : selectedDb}
                        onChange={pickDb}
                        options={otherDbs.filter((d) => d.type === "bird").map((d) => ({ id: d.id, label: d.name, meta: `${d.table_count} tables · ${d.size_mb ? d.size_mb.toFixed(1) + " MB" : "—"}` }))}
                        placeholder="select another database" />
                    </div>
                  )}
                </div>
              )}
            </motion.section>
          )}

          {/* STEP 2: Finalize — two-column: options left, summary right */}
          {step === 2 && (
            <motion.section key="s2" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} transition={{ duration: 0.35 }}>
              <SectionHeader number="03" label="finalize" meta="review · tweak · launch" />

              <div className="flex gap-8 items-start">
                {/* Left: session name + augmentation options */}
                <div className="flex-1 min-w-0">
                  {/* Current selections */}
                  <div className="flex items-center gap-3 mb-6 flex-wrap">
                    <button type="button" onClick={() => setSelectedModel(null)}
                      className="inline-flex items-center gap-2 px-3 py-[6px] border border-ink/20 hover:border-ink/40 transition-colors font-mono text-[10px] tracking-[0.16em] uppercase text-brown-soft hover:text-ink">
                      <span className="text-stamp">✓</span>
                      <span>model: {displayNameFor(selectedModel!, allModels)}</span>
                      <span className="text-[9px]">↻</span>
                    </button>
                    <button type="button" onClick={() => setSelectedDb(null)}
                      className="inline-flex items-center gap-2 px-3 py-[6px] border border-ink/20 hover:border-ink/40 transition-colors font-mono text-[10px] tracking-[0.16em] uppercase text-brown-soft hover:text-ink">
                      <span className="text-stamp">✓</span>
                      <span>database: {selectedDb}</span>
                      <span className="text-[9px]">↻</span>
                    </button>
                  </div>

                  {/* Session name */}
                  <div className="mb-6">
                    <label className="block font-mono text-[10px] tracking-[0.22em] uppercase text-brown mb-2">
                      session name <span className="text-oxblood">· required</span>
                    </label>
                    <input type="text" value={sessionName} onChange={(e) => setSessionName(e.target.value)}
                      placeholder={selectedDbObj ? `${selectedDbObj.id} — ${displayNameFor(selectedModel!, allModels).toLowerCase()}` : "enter a name for this session"}
                      className="w-full px-4 py-3 bg-paper border border-ink/20 focus:border-ink/60 outline-none font-mono text-[13px] text-ink placeholder:text-brown-soft transition-colors" />
                  </div>

                  {/* Advanced inference options */}
                  <div>
                    <button type="button" onClick={() => setShowAdvanced((s) => !s)}
                      className={cn(
                        "inline-flex items-center gap-2 px-4 py-[7px] border font-mono text-[11px] tracking-[0.2em] uppercase transition-colors",
                        augsCount > 0 ? "border-oxblood/70 text-oxblood bg-oxblood/[0.04]" : "border-ink/40 text-ink-soft hover:border-ink hover:text-ink",
                      )}>
                      <span>{showAdvanced ? "▴" : "▾"}</span>
                      <span>{showAdvanced ? "hide" : "show"} inference options</span>
                      {augsCount > 0 && <span className="font-bold">· {augsCount} on</span>}
                    </button>

                    <AnimatePresence>
                      {showAdvanced && (
                        <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }}
                          transition={{ duration: 0.25 }} className="overflow-hidden">
                          <div className="max-h-[340px] overflow-y-auto pt-5 pr-1">
                          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                            <AugChip label="SQL Repair" technical="sql-repair"
                              description="Auto-fix wrong table names, missing backticks, syntax errors."
                              cost={{ level: "free", label: "free · 0 ms" }}
                              active={!!augs.sql_repair} onClick={() => toggleAug("sql_repair", !augs.sql_repair)} />
                            <AugChip label="Auto-Retry" technical="self-correct"
                              description="Re-send errors to the model for another attempt."
                              cost={{ level: "cheap", label: "+1 LLM call on failure" }}
                              active={!!augs.self_correct} onClick={() => toggleAug("self_correct", !augs.self_correct)} />
                            <AugNumeric label="Few-Shot Examples" technical="few-shot"
                              description="Inject k similar (question, SQL) pairs as context."
                              cost={{ level: "medium", label: "+~1 s embedding lookup" }}
                              value={augs.few_shot_k ?? 0} min={0} max={8} threshold={1}
                              onChange={(v) => toggleAug("few_shot_k", v)} />
                            <AugChip label="Schema Linking" technical="schema-link"
                              description="LLM pre-filters relevant tables/columns."
                              cost={{ level: "medium", label: "+1 LLM call" }}
                              active={!!augs.schema_link_model}
                              onClick={() => toggleAug("schema_link_model", !augs.schema_link_model ? (selectedModel ?? null) : null)} />
                            <AugNumeric label="Majority Voting" technical="major-voting"
                              description="Generate n samples, return the most common SQL."
                              cost={{ level: "expensive", label: "+n× generation time" }}
                              value={augs.n_samples ?? 1} min={1} max={8} threshold={2}
                              onChange={(v) => toggleAug("n_samples", v > 1 ? v : 1)} />
                          </div>
                          </div>
                          {augsCount > 0 && (
                            <button type="button" onClick={() => setAugs({})}
                              className="mt-3 font-mono text-[9px] tracking-[0.18em] uppercase text-brown-soft hover:text-ink transition-colors">↺ reset all</button>
                          )}
                        </motion.div>
                      )}
                    </AnimatePresence>
                  </div>
                </div>

                {/* Right: Session Summary + Start */}
                <div className="w-[300px] flex-shrink-0">
                  <div className="border border-ink/15 bg-paper-deep/40 p-5">
                    <div className="font-mono text-[10px] tracking-[0.24em] uppercase text-oxblood mb-4">session summary</div>
                    <SummaryRow label="model" value={displayNameFor(selectedModel!, allModels)} />
                    <SummaryRow label="database" value={selectedDb!} />
                    <SummaryRow label="options" value={augsCount > 0 ? `${augsCount} active` : "baseline"} />
                    {sessionName.trim() && <SummaryRow label="name" value={sessionName.trim()} />}

                    <button type="button" onClick={handleStart} disabled={!canStart}
                      className={cn(
                        "w-full mt-5 py-3 font-mono text-[13px] tracking-[0.22em] uppercase transition-all duration-200 flex items-center justify-center gap-3",
                        canStart ? "bg-oxblood text-paper hover:bg-oxblood-soft active:scale-[0.98]" : "bg-ink/10 text-brown-soft cursor-not-allowed",
                      )}>
                      <span>{createMut.isPending ? "Starting…" : "Start Session"}</span>
                      {canStart && <span>→</span>}
                    </button>
                    {createMut.error instanceof Error && (
                      <div className="mt-3 font-mono text-[11px] text-oxblood">· {createMut.error.message}</div>
                    )}
                  </div>
                </div>
              </div>
            </motion.section>
          )}
        </AnimatePresence>

        <div className="mt-24 flex items-center justify-between font-mono text-[9.5px] tracking-[0.24em] uppercase text-brown-soft">
          <span>inkling · text-to-sql, on your machine</span>
          <span>sheet 02 / 03</span>
        </div>
      </div>
    </main>
  );
}

function SectionHeader({ number, label, meta }: { number: string; label: string; meta?: string }) {
  return (
    <div className="flex items-baseline justify-between border-b border-ink/15 pb-3 mb-6 gap-6">
      <div className="flex items-baseline gap-4 min-w-0">
        <span className="font-mono text-[10.5px] tracking-[0.24em] uppercase text-oxblood">§ {number}</span>
        <span className="font-mono text-[10.5px] tracking-[0.24em] uppercase text-ink">{label}</span>
      </div>
      {meta && <span className="font-mono text-[10px] tracking-[0.22em] uppercase text-brown-soft text-right">{meta}</span>}
    </div>
  );
}

function SummaryRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between py-2.5 border-b border-ink/10 last:border-b-0">
      <span className="font-mono text-[10px] tracking-[0.18em] uppercase text-brown-soft">{label}</span>
      <span className="font-mono text-[12px] text-ink text-right max-w-[55%] truncate">{value}</span>
    </div>
  );
}
