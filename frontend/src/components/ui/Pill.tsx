import clsx from "clsx";
import type { MouseEvent, ReactNode } from "react";

type Size = "xs" | "sm" | "md";
type Tone = "neutral" | "accent" | "ghost" | "danger";

const SIZE_CLASSES: Record<Size, string> = {
  xs: "px-2 py-[2px] text-[9px] tracking-[0.18em]",
  sm: "px-3 py-[5px] text-[10px] tracking-[0.18em]",
  md: "px-4 py-[7px] text-[11px] tracking-[0.2em]",
};

const TONE_CLASSES: Record<Tone, string> = {
  neutral: "border-ink/40 text-ink-soft bg-ink/[0.02] hover:border-ink hover:text-ink hover:bg-ink/[0.05]",
  accent:  "border-oxblood/70 text-oxblood bg-oxblood/[0.04] hover:bg-oxblood hover:text-paper hover:border-oxblood",
  ghost:   "border-transparent text-brown-soft hover:text-ink hover:border-ink/30 bg-transparent",
  danger:  "border-oxblood text-oxblood bg-oxblood/[0.05] hover:bg-oxblood hover:text-paper",
};

export function Pill({
  children, onClick, size = "sm", tone = "neutral",
  leadingIcon, trailingIcon, disabled, type = "button", className,
}: {
  children: ReactNode;
  onClick?: (e: MouseEvent<HTMLButtonElement>) => void;
  size?: Size;
  tone?: Tone;
  leadingIcon?: ReactNode;
  trailingIcon?: ReactNode;
  disabled?: boolean;
  type?: "button" | "submit";
  className?: string;
}) {
  return (
    <button
      type={type}
      onClick={onClick}
      disabled={disabled}
      className={clsx(
        "inline-flex items-center gap-2 border font-mono uppercase transition-colors duration-150 select-none",
        SIZE_CLASSES[size],
        TONE_CLASSES[tone],
        disabled && "opacity-40 cursor-not-allowed hover:!border-ink/40 hover:!text-ink-soft hover:!bg-ink/[0.02]",
        className,
      )}
    >
      {leadingIcon && <span className="leading-none">{leadingIcon}</span>}
      <span>{children}</span>
      {trailingIcon && <span className="leading-none">{trailingIcon}</span>}
    </button>
  );
}
