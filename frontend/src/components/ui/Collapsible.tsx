import { useEffect, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import clsx from "clsx";

export type StepStatus = "pending" | "running" | "done" | "error" | "skipped";

const STATUS_META: Record<StepStatus, { color: string; label: string }> = {
  pending: { color: "text-brown-soft/50", label: "○" },
  running: { color: "text-gold-bright",   label: "⟳" },
  done:    { color: "text-stamp",         label: "✓" },
  error:   { color: "text-oxblood",       label: "✕" },
  skipped: { color: "text-brown-soft/40", label: "·" },
};

export function Collapsible({
  title, status = "done", subtitle, defaultOpen = false, forceOpen,
  children, onOpenChange,
}: {
  title: string;
  status?: StepStatus;
  subtitle?: string | null;
  defaultOpen?: boolean;
  forceOpen?: boolean;
  children: React.ReactNode;
  onOpenChange?: (open: boolean) => void;
}) {
  const [open, setOpen] = useState(defaultOpen);

  useEffect(() => {
    if (typeof forceOpen === "boolean") setOpen(forceOpen);
  }, [forceOpen]);

  const meta = STATUS_META[status];
  const enabled = status !== "pending";
  const showSpinner = status === "running";

  function toggle() {
    if (!enabled) return;
    const next = !open;
    setOpen(next);
    onOpenChange?.(next);
  }

  return (
    <div className="border border-ink/15 bg-paper">
      <button
        type="button"
        onClick={toggle}
        disabled={!enabled}
        className={clsx(
          "w-full flex items-center gap-3 px-4 py-3 text-left transition-colors",
          enabled
            ? "hover:bg-ink/[0.025] cursor-pointer"
            : "cursor-default",
        )}
      >
        <span className={clsx(
          "flex-shrink-0 w-4 text-center font-mono text-[13px]",
          meta.color,
          showSpinner && "animate-spin inline-block",
        )}>
          {meta.label}
        </span>
        <span className="font-mono text-[12.5px] tracking-[0.02em] text-ink flex-1 truncate">
          {title}
        </span>
        {subtitle && (
          <span className="font-mono text-[10.5px] text-brown-soft truncate max-w-[40ch]">
            {subtitle}
          </span>
        )}
        <span className={clsx(
          "flex-shrink-0 font-mono text-[11px] transition-transform",
          enabled ? "text-brown-soft" : "text-brown-soft/40",
          open && "rotate-180",
        )}>
          ▾
        </span>
      </button>
      <AnimatePresence initial={false}>
        {open && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.2 }}
            className="overflow-hidden border-t border-ink/10"
          >
            <div className="px-4 py-4">
              {children}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
