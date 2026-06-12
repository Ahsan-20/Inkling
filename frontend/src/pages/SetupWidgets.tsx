import { useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import type { ModelInfo, DatabaseSummary } from "@/lib/types";
import { deleteDatabase } from "@/lib/api";
import { Pill } from "@/components/ui/Pill";

/* ── types ── */
export type FeaturedModel = {
  id: string; displayName: string; tagline: string;
  badge?: { label: string; tone: "best" | "balanced" | "fast" };
};
export type FeaturedDb = { id: string; tagline: string };
export type CostLevel = "free" | "cheap" | "medium" | "expensive";

/* ── data ── */
export const FEATURED_MODELS: FeaturedModel[] = [
  { id: "a-kore/Arctic-Text2SQL-R1-7B:latest", displayName: "Arctic-Text2SQL-R1", tagline: "RL-trained · 7B · highest accuracy", badge: { label: "best", tone: "best" } },
  { id: "qwen3:8b", displayName: "Qwen3 8B", tagline: "general · 8B · thinking mode", badge: { label: "balanced", tone: "balanced" } },
  { id: "hf.co/mradermacher/OmniSQL-7B-GGUF:Q4_K_M", displayName: "OmniSQL 7B", tagline: "specialist · 7B · Q4 quantized" },
  { id: "hf.co/lINoRIl/qwen3-4B-text2sql-gguf-q4km:latest", displayName: "Qwen3-4B (finetuned)", tagline: "fast · 4B · trained on BIRD", badge: { label: "fast", tone: "fast" } },
];
export const FEATURED_DBS: FeaturedDb[] = [
  { id: "california_schools", tagline: "small · 3 tables · school records" },
  { id: "card_games", tagline: "medium · 6 tables · card data" },
  { id: "european_football_2", tagline: "large · 7 tables · 25k matches" },
];

export function modelShort(m: ModelInfo): string {
  const base = m.name.split("/").pop() ?? m.name;
  return m.tag ? `${base}:${m.tag}` : base;
}
export function displayNameFor(modelId: string, all: ModelInfo[]): string {
  const f = FEATURED_MODELS.find((x) => x.id === modelId);
  if (f) return f.displayName;
  const m = all.find((x) => x.id === modelId);
  return m ? modelShort(m) : modelId;
}

/* ── Stepper ── */
const STEPS = ["model", "database", "finalize"] as const;
export function StepIndicator({ current }: { current: number }) {
  return (
    <div className="flex items-center gap-1">
      {STEPS.map((label, i) => {
        const done = i < current;
        const active = i === current;
        return (
          <div key={label} className="flex items-center gap-1">
            {i > 0 && (
              <div className={clsx("w-8 h-px mx-1", done ? "bg-stamp" : "bg-ink/15")} />
            )}
            <div className="flex items-center gap-2">
              <span className={clsx(
                "inline-flex items-center justify-center w-6 h-6 text-[10px] font-mono border transition-all duration-300",
                done ? "bg-stamp border-stamp text-paper" :
                active ? "border-oxblood text-oxblood bg-oxblood/[0.08]" :
                "border-ink/20 text-brown-soft"
              )}>
                {done ? "✓" : `0${i + 1}`}
              </span>
              <span className={clsx(
                "font-mono text-[10px] tracking-[0.2em] uppercase hidden sm:inline",
                done ? "text-stamp" : active ? "text-ink" : "text-brown-soft"
              )}>{label}</span>
            </div>
          </div>
        );
      })}
    </div>
  );
}

/* ── ModelCard (compact) ── */
export function ModelCard({ featured, model, selected, onSelect }: {
  featured: FeaturedModel; model: ModelInfo; selected: boolean; onSelect: () => void;
}) {
  return (
    <button type="button" onClick={onSelect} className={clsx(
      "text-left p-4 border transition-all duration-200 relative group rounded-sm",
      selected ? "border-oxblood bg-oxblood/[0.06] shadow-[0_0_20px_-6px_rgba(231,76,60,0.15)]"
        : "border-ink/15 hover:border-ink/40 hover:bg-ink/[0.03]",
    )}>
      <div className="flex items-center justify-between gap-2 mb-1.5">
        <span className="font-sans font-semibold text-[14px] text-ink leading-tight">{featured.displayName}</span>
        <div className="flex items-center gap-2 flex-shrink-0">
          {featured.badge && (
            <span className={clsx("font-mono text-[8px] tracking-[0.2em] uppercase px-1.5 py-[1px] border rounded-sm",
              featured.badge.tone === "best" ? "border-stamp/40 bg-stamp/10 text-stamp" :
              featured.badge.tone === "balanced" ? "border-gold/40 bg-gold/10 text-gold-bright" :
              "border-oxblood/40 bg-oxblood/10 text-oxblood"
            )}>
              {featured.badge.label}
            </span>
          )}
          {selected && <span className="text-oxblood text-[11px]">✓</span>}
        </div>
      </div>
      <div className="font-mono text-[10px] tracking-[0.14em] uppercase text-brown mb-2">{featured.tagline}</div>
      <div className="font-mono text-[9.5px] text-brown-soft flex items-center gap-2 border-t border-ink/10 pt-1.5">
        <span>{model.size_gb.toFixed(1)} GB</span>
        {model.supports_thinking && <span className="text-stamp">↻ thinks</span>}
        <span className="ml-auto text-stamp text-[8px] tracking-[0.16em] uppercase">installed</span>
      </div>
    </button>
  );
}

/* ── MissingModelCard ── */
export function MissingModelCard({ featured }: { featured: FeaturedModel }) {
  const [copied, setCopied] = useState(false);
  const cmd = `ollama pull ${featured.id}`;
  async function copy(e: React.MouseEvent) {
    e.stopPropagation();
    try { await navigator.clipboard.writeText(cmd); setCopied(true); setTimeout(() => setCopied(false), 1500); } catch {}
  }
  return (
    <div className="p-4 border border-dashed border-ink/20 bg-ink/[0.015] opacity-60 rounded-sm">
      <div className="font-sans font-medium text-[14px] text-ink mb-1">{featured.displayName}</div>
      <div className="font-mono text-[10px] tracking-[0.14em] uppercase text-brown mb-2">{featured.tagline}</div>
      <div className="flex items-center gap-2 border-t border-ink/10 pt-2">
        <code className="font-mono text-[10px] text-ink/70 truncate flex-1">{cmd}</code>
        <Pill onClick={copy} size="xs" tone={copied ? "accent" : "neutral"} leadingIcon={<span>{copied ? "✓" : "⎘"}</span>}>
          {copied ? "copied" : "copy"}
        </Pill>
      </div>
    </div>
  );
}

/* ── DatabaseCard ── */
export function DatabaseCard({ featured, db, selected, onSelect }: {
  featured: FeaturedDb; db: DatabaseSummary; selected: boolean; onSelect: () => void;
}) {
  return (
    <button type="button" onClick={onSelect} className={clsx(
      "text-left p-4 border transition-all duration-200 relative rounded-sm",
      selected ? "border-oxblood bg-oxblood/[0.06] shadow-[0_0_20px_-6px_rgba(231,76,60,0.15)]"
        : "border-ink/15 hover:border-ink/40 hover:bg-ink/[0.03]",
    )}>
      <div className="flex items-center justify-between mb-1">
        <span className="font-sans font-semibold text-[14px] text-ink">{db.name}</span>
        {selected && <span className="text-oxblood text-[11px]">✓</span>}
      </div>
      <div className="font-mono text-[10px] tracking-[0.14em] uppercase text-brown mb-2">{featured.tagline}</div>
      <div className="font-mono text-[9.5px] text-brown-soft border-t border-ink/10 pt-1.5">
        {db.size_mb ? `${db.size_mb.toFixed(1)} MB` : "—"}
      </div>
    </button>
  );
}

/* ── UserUploadCard ── */
export function UserUploadCard({ db, selected, onSelect, onDeleted }: {
  db: DatabaseSummary; selected: boolean; onSelect: () => void; onDeleted: () => void;
}) {
  const [confirming, setConfirming] = useState(false);
  const qc = useQueryClient();
  const del = useMutation({
    mutationFn: () => deleteDatabase(db.id),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["databases"] }); onDeleted(); },
  });
  function clickDel(e: React.MouseEvent) {
    e.preventDefault(); e.stopPropagation();
    if (!confirming) { setConfirming(true); setTimeout(() => setConfirming(false), 3000); return; }
    del.mutate();
  }
  return (
    <div className="relative group">
      <button type="button" onClick={onSelect} className={clsx(
        "w-full text-left p-4 border transition-all duration-200 rounded-sm",
        selected ? "border-oxblood bg-oxblood/[0.06]" : "border-ink/15 hover:border-ink/40 hover:bg-ink/[0.03]",
      )}>
        <div className="flex items-center justify-between mb-1">
          <span className="font-sans font-semibold text-[14px] text-ink pr-8">{db.name}</span>
          <span className="font-mono text-[8px] tracking-[0.16em] uppercase text-stamp">uploaded</span>
        </div>
        <div className="font-mono text-[10px] text-brown">{db.table_count} table{db.table_count === 1 ? "" : "s"}</div>
        <div className="font-mono text-[9.5px] text-brown-soft border-t border-ink/10 pt-1.5 mt-1.5">
          {db.size_mb ? `${db.size_mb.toFixed(1)} MB` : "—"}
        </div>
      </button>
      <div className={clsx(
        "absolute bottom-2 right-2 flex items-center gap-1 transition-opacity",
        confirming ? "opacity-100" : "opacity-0 group-hover:opacity-100",
      )}>
        {confirming ? (
          <>
            <button type="button" onClick={clickDel} disabled={del.isPending}
              className={clsx("px-2 py-[2px] border border-oxblood bg-oxblood text-paper font-mono text-[9px] tracking-[0.18em] uppercase", del.isPending && "opacity-50")}>
              {del.isPending ? "…" : "✓ delete"}
            </button>
            <button type="button" onClick={(e) => { e.preventDefault(); e.stopPropagation(); setConfirming(false); }}
              className="px-2 py-[2px] border border-ink/40 bg-paper text-ink-soft font-mono text-[9px] tracking-[0.18em] uppercase">cancel</button>
          </>
        ) : (
          <button type="button" onClick={clickDel} aria-label="delete"
            className="w-6 h-6 flex items-center justify-center border border-ink/30 bg-paper hover:border-oxblood hover:text-oxblood text-brown text-[12px] transition-colors">×</button>
        )}
      </div>
    </div>
  );
}

/* ── Augmentation Chip Toggle ── */
export function AugChip({ label, description, cost, active, onClick }: {
  label: string; technical?: string; description: string;
  cost: { level: CostLevel; label: string }; active: boolean; onClick: () => void;
}) {
  const COST_COLOR: Record<CostLevel, string> = { free: "text-stamp", cheap: "text-stamp", medium: "text-gold-bright", expensive: "text-oxblood" };
  return (
    <button type="button" onClick={onClick} className={clsx(
      "text-left p-3 border transition-all duration-200 rounded-sm",
      active ? "border-oxblood bg-oxblood/[0.06]" : "border-ink/15 hover:border-ink/30 bg-ink/[0.01]",
    )}>
      <div className="flex items-center justify-between gap-2 mb-1">
        <div className="flex items-center gap-2">
          <CheckBox active={active} />
          <span className="font-sans font-medium text-[13px] text-ink">{label}</span>
        </div>
        <span className={clsx("font-mono text-[8px] tracking-[0.16em] uppercase", COST_COLOR[cost.level])}>{cost.level}</span>
      </div>
      <div className="font-sans text-[11px] text-brown leading-relaxed ml-6">{description}</div>
      <div className="font-mono text-[9px] text-brown-soft mt-1 ml-6">{cost.label}</div>
    </button>
  );
}

/* ── Numeric Aug with stepper ── */
export function AugNumeric({ label, technical, description, cost, value, min, max, threshold, onChange }: {
  label: string; technical: string; description: string;
  cost: { level: CostLevel; label: string };
  value: number; min: number; max: number; threshold: number;
  onChange: (v: number) => void;
}) {
  const active = value >= threshold;
  const COST_COLOR: Record<CostLevel, string> = { free: "text-stamp", cheap: "text-stamp", medium: "text-gold-bright", expensive: "text-oxblood" };
  function toggle() { onChange(active ? min : Math.max(threshold, min + 1)); }
  return (
    <div className={clsx(
      "text-left p-3 border transition-all duration-200 rounded-sm",
      active ? "border-oxblood bg-oxblood/[0.06]" : "border-ink/15 bg-ink/[0.01]",
    )}>
      <div className="flex items-center justify-between gap-2 mb-1">
        <button type="button" onClick={toggle} className="flex items-center gap-2">
          <CheckBox active={active} />
          <span className="font-sans font-medium text-[13px] text-ink">{label}</span>
        </button>
        <span className={clsx("font-mono text-[8px] tracking-[0.16em] uppercase", COST_COLOR[cost.level])}>{cost.level}</span>
      </div>
      <div className="font-sans text-[11px] text-brown leading-relaxed ml-6">{description}</div>
      <AnimatePresence>
        {active && (
          <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }}
            className="overflow-hidden ml-6 mt-2">
            <div className="flex items-center gap-2">
              <span className="font-mono text-[10px] text-brown-soft">{technical === "few-shot" ? "k =" : "n ="}</span>
              <Stepper value={value} min={threshold} max={max} onChange={onChange} />
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

/* ── Stepper ── */
function Stepper({ value, min, max, onChange }: { value: number; min: number; max: number; onChange: (v: number) => void }) {
  return (
    <div className="inline-flex items-center border border-ink/30 select-none">
      <button type="button" onClick={() => onChange(Math.max(min, value - 1))} disabled={value <= min}
        className="px-2 py-0.5 text-ink hover:bg-ink/10 transition-colors disabled:opacity-30 font-mono text-[11px]">−</button>
      <span className="px-2.5 py-0.5 font-mono text-[11px] tabular-nums border-x border-ink/30 min-w-[2ch] text-center text-ink">{value}</span>
      <button type="button" onClick={() => onChange(Math.min(max, value + 1))} disabled={value >= max}
        className="px-2 py-0.5 text-ink hover:bg-ink/10 transition-colors disabled:opacity-30 font-mono text-[11px]">+</button>
    </div>
  );
}

/* ── CheckBox ── */
function CheckBox({ active }: { active: boolean }) {
  return (
    <div className={clsx(
      "w-3.5 h-3.5 border-2 flex items-center justify-center flex-shrink-0 transition-colors",
      active ? "border-oxblood bg-oxblood" : "border-ink/40",
    )}>
      {active && (
        <svg viewBox="0 0 16 16" className="w-2.5 h-2.5 text-paper" fill="none" stroke="currentColor" strokeWidth="3">
          <path d="M3 8 L7 12 L13 4" />
        </svg>
      )}
    </div>
  );
}

/* ── Skeleton ── */
export function CardSkeletonGrid({ count = 4 }: { count?: number }) {
  return (
    <div className={clsx("grid gap-3", count === 3 ? "grid-cols-1 sm:grid-cols-3" : "grid-cols-1 sm:grid-cols-2")}>
      {Array.from({ length: count }).map((_, i) => (
        <div key={i} className="p-4 border border-ink/15 h-[100px] animate-pulse rounded-sm">
          <div className="h-3 w-28 bg-ink/10 mb-3" /><div className="h-2 w-36 bg-ink/8" />
        </div>
      ))}
    </div>
  );
}

/* ── ErrorRow ── */
export function ErrorRow({ children, onRetry }: { children: React.ReactNode; onRetry?: () => void }) {
  return (
    <div className="p-4 border border-oxblood/40 bg-oxblood/[0.03] flex items-start justify-between gap-4 rounded-sm">
      <div className="font-sans text-[13px] text-ink">{children}</div>
      {onRetry && <Pill onClick={onRetry} tone="accent" trailingIcon={<span>→</span>}>retry</Pill>}
    </div>
  );
}

/* ── Summary Panel (right sidebar) ── */
export function SummaryPanel({ selectedModel, selectedDb, allModels, augsCount, sessionName, canStart, loading, error, onStart, onChangeName }: {
  selectedModel: string | null; selectedDb: string | null; allModels: ModelInfo[];
  augsCount: number; sessionName: string; canStart: boolean; loading: boolean;
  error: string | null; onStart: () => void; onChangeName: (v: string) => void;
}) {
  const modelLabel = selectedModel ? displayNameFor(selectedModel, allModels) : null;
  const dbLabel = selectedDb ?? null;
  return (
    <div className="border border-ink/15 bg-paper-deep/50 p-5 rounded-sm">
      <div className="font-mono text-[10px] tracking-[0.24em] uppercase text-oxblood mb-4">session summary</div>

      <SummaryRow label="model" value={modelLabel} />
      <SummaryRow label="database" value={dbLabel} />
      <SummaryRow label="augmentations" value={augsCount > 0 ? `${augsCount} active` : "baseline"} />

      <div className="mt-5 mb-5">
        <label className="block font-mono text-[9px] tracking-[0.2em] uppercase text-brown-soft mb-1.5">session name · optional</label>
        <input type="text" value={sessionName} onChange={(e) => onChangeName(e.target.value)}
          placeholder="auto-named if blank"
          className="w-full px-3 py-2 bg-paper border border-ink/20 focus:border-ink/50 outline-none font-mono text-[12px] text-ink placeholder:text-brown-soft/60 transition-colors rounded-sm" />
      </div>

      <button type="button" onClick={onStart} disabled={!canStart} className={clsx(
        "w-full py-3 font-mono text-[12px] tracking-[0.22em] uppercase transition-all duration-200 flex items-center justify-center gap-2 rounded-sm",
        canStart
          ? "bg-oxblood text-paper hover:bg-oxblood-soft active:scale-[0.98]"
          : "bg-ink/10 text-brown-soft cursor-not-allowed",
      )}>
        <span>{loading ? "Starting…" : "Start Session"}</span>
        {canStart && <span>→</span>}
      </button>

      {error && <div className="mt-3 font-mono text-[11px] text-oxblood">· {error}</div>}
    </div>
  );
}

function SummaryRow({ label, value }: { label: string; value: string | null }) {
  return (
    <div className="flex items-center justify-between py-2 border-b border-ink/10">
      <span className="font-mono text-[10px] tracking-[0.18em] uppercase text-brown-soft">{label}</span>
      <span className={clsx("font-mono text-[11px] text-right max-w-[60%] truncate",
        value ? "text-ink" : "text-brown-soft/50 italic"
      )}>{value ?? "not set"}</span>
    </div>
  );
}
