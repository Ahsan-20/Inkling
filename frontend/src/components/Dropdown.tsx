import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import clsx from "clsx";

export type DropdownOption = {
  id: string;
  label: string;
  meta?: string;
};

export function Dropdown({
  value, onChange, options, placeholder, emptyLabel,
}: {
  value: string | null;
  onChange: (id: string) => void;
  options: DropdownOption[];
  placeholder: string;
  emptyLabel?: string;
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    function handleClick(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    }
    function handleKey(e: KeyboardEvent) {
      if (e.key === "Escape") setOpen(false);
    }
    document.addEventListener("mousedown", handleClick);
    document.addEventListener("keydown", handleKey);
    return () => {
      document.removeEventListener("mousedown", handleClick);
      document.removeEventListener("keydown", handleKey);
    };
  }, [open]);

  const selected = options.find((o) => o.id === value) || null;

  return (
    <div ref={ref} className="relative w-full">
      <button
        type="button"
        onClick={() => setOpen((s) => !s)}
        disabled={options.length === 0}
        className={clsx(
          "w-full flex items-center justify-between gap-3 px-4 py-3 border text-left transition-colors",
          options.length === 0
            ? "border-ink/10 text-brown-soft cursor-not-allowed"
            : "border-ink/20 hover:border-ink/40",
        )}
      >
        <span className={clsx(
          "font-mono text-[12px] truncate",
          selected ? "text-ink" : "text-brown-soft",
        )}>
          {options.length === 0 ? (emptyLabel ?? placeholder) : selected ? selected.label : placeholder}
        </span>
        {options.length > 0 && (
          <span className={clsx(
            "font-mono text-[11px] text-brown-soft transition-transform",
            open && "rotate-180",
          )}>
            ▾
          </span>
        )}
      </button>

      <AnimatePresence>
        {open && options.length > 0 && (
          <motion.div
            initial={{ opacity: 0, y: -4 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -4 }}
            transition={{ duration: 0.12 }}
            className="absolute top-full left-0 right-0 mt-1 max-h-[260px] overflow-y-auto border border-ink/30 bg-paper z-30 shadow-[0_4px_20px_-4px_rgba(0,0,0,0.4)]"
          >
            {options.map((o) => (
              <button
                key={o.id}
                type="button"
                onClick={() => { onChange(o.id); setOpen(false); }}
                className={clsx(
                  "w-full text-left px-4 py-3 border-b border-ink/10 last:border-b-0 transition-colors",
                  value === o.id
                    ? "bg-oxblood/[0.06] text-oxblood"
                    : "text-ink hover:bg-ink/[0.04]",
                )}
              >
                <div className="font-mono text-[12px] truncate">{o.label}</div>
                {o.meta && (
                  <div className="font-mono text-[10px] tracking-[0.18em] uppercase text-brown-soft mt-1">
                    {o.meta}
                  </div>
                )}
              </button>
            ))}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
