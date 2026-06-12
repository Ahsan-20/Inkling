import { useEffect, useRef, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import clsx from "clsx";
import { exportSessionAsTraining, type TrainingExportFormat } from "@/lib/api";

const FORMATS: Array<{
  id: TrainingExportFormat;
  label: string;
  hint: string;
}> = [
  { id: "chatml", label: "ChatML",  hint: "OpenAI messages format · system/user/assistant" },
  { id: "alpaca", label: "Alpaca",  hint: "instruction · input · output" },
  { id: "bird",   label: "BIRD",    hint: "db_id · question · SQL · evidence" },
  { id: "raw",    label: "Raw",     hint: "all fields including natural answers" },
];

export function TrainingExportMenu({ sessionId, disabled }: {
  sessionId: string;
  disabled?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState<TrainingExportFormat | null>(null);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    function onClick(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    }
    function onKey(e: KeyboardEvent) { if (e.key === "Escape") setOpen(false); }
    document.addEventListener("mousedown", onClick);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onClick);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  async function pick(format: TrainingExportFormat) {
    setBusy(format);
    try {
      const { blob, filename, examples } = await exportSessionAsTraining(sessionId, format);
      if (examples === 0) {
        window.alert("No exportable turns yet — finish at least one successful turn first.");
        return;
      }
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      setTimeout(() => URL.revokeObjectURL(url), 0);
      setOpen(false);
    } catch (e) {
      window.alert(`Export failed: ${e instanceof Error ? e.message : "unknown"}`);
    } finally {
      setBusy(null);
    }
  }

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={() => setOpen((s) => !s)}
        disabled={disabled}
        className={clsx(
          "inline-flex items-center gap-2 px-3 py-[6px] border font-mono text-[10px] tracking-[0.18em] uppercase transition-colors",
          disabled
            ? "border-ink/20 text-brown-soft cursor-not-allowed"
            : "border-stamp/55 text-stamp bg-stamp/[0.05] hover:bg-stamp hover:text-paper hover:border-stamp",
        )}
      >
        <span>⬇</span>
        <span>Export Training Data</span>
        <span className="text-[8px] opacity-60">{open ? "▴" : "▾"}</span>
      </button>

      <AnimatePresence>
        {open && (
          <motion.div
            initial={{ opacity: 0, y: -4 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -4 }}
            transition={{ duration: 0.12 }}
            className="absolute top-full right-0 mt-1 w-[300px] border border-ink/30 bg-paper z-30 shadow-[0_8px_24px_-8px_rgba(0,0,0,0.4)]"
          >
            <div className="px-4 py-2.5 border-b border-ink/10 font-mono text-[10px] tracking-[0.2em] uppercase text-brown">
              choose a training format
            </div>
            {FORMATS.map((f) => (
              <button
                key={f.id}
                type="button"
                onClick={() => pick(f.id)}
                disabled={!!busy}
                className={clsx(
                  "w-full text-left px-4 py-3 border-b border-ink/8 last:border-b-0 transition-colors",
                  busy === f.id ? "bg-stamp/[0.06]" : "hover:bg-ink/[0.03]",
                )}
              >
                <div className="flex items-center justify-between mb-1">
                  <span className="font-sans font-medium text-[13px] text-ink">{f.label}</span>
                  <span className="font-mono text-[9px] tracking-[0.18em] uppercase text-brown-soft">
                    {busy === f.id ? "downloading…" : ".jsonl"}
                  </span>
                </div>
                <div className="font-mono text-[10.5px] text-brown">{f.hint}</div>
              </button>
            ))}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
