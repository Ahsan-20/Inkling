import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { motion, AnimatePresence } from "framer-motion";
import clsx from "clsx";
import { listSessions, deleteSession } from "@/lib/api";
import type { SessionSummary } from "@/lib/types";
import { Pill } from "@/components/ui/Pill";

const PREVIEW_COUNT = 3;

function timeAgo(iso: string): string {
  const diffMs = Date.now() - new Date(iso).getTime();
  if (diffMs < 0) return "just now";
  const min = Math.round(diffMs / 60_000);
  if (min < 1)   return "just now";
  if (min < 60)  return `${min}m ago`;
  const hr = Math.round(min / 60);
  if (hr < 24)   return `${hr}h ago`;
  const day = Math.round(hr / 24);
  if (day < 30)  return `${day}d ago`;
  const mo = Math.round(day / 30);
  return `${mo}mo ago`;
}

function shortModel(modelId: string): string {
  const base = modelId.split("/").pop() ?? modelId;
  return base.replace(/-gguf.*$/i, "").replace(/:latest$/, "");
}

export function RecentSessions() {
  const [showAll, setShowAll] = useState(false);
  const { data: sessions = [], isLoading } = useQuery({
    queryKey: ["sessions"],
    queryFn: () => listSessions(50),
  });

  if (isLoading || sessions.length === 0) return null;

  const visible = showAll ? sessions : sessions.slice(0, PREVIEW_COUNT);
  const moreCount = sessions.length - PREVIEW_COUNT;

  return (
    <motion.section
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.5 }}
      className="mb-14"
    >
      <div className="flex items-baseline justify-between border-b border-ink/15 pb-3 mb-5 gap-6">
        <div className="flex items-baseline gap-4">
          <span className="font-mono text-[10.5px] tracking-[0.24em] uppercase text-oxblood">
            §
          </span>
          <span className="font-mono text-[10.5px] tracking-[0.24em] uppercase text-ink">
            continue a workspace
          </span>
        </div>
        <span className="font-mono text-[10px] tracking-[0.22em] uppercase text-brown-soft">
          {sessions.length} on record
        </span>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        <AnimatePresence initial={false}>
          {visible.map((s, i) => (
            <SessionCard key={s.id} session={s} index={i} />
          ))}
        </AnimatePresence>
      </div>

      {moreCount > 0 && (
        <div className="mt-4">
          <Pill
            onClick={() => setShowAll((s) => !s)}
            size="xs"
            leadingIcon={<span>{showAll ? "−" : "+"}</span>}
          >
            {showAll ? "show fewer" : `see ${moreCount} more`}
          </Pill>
        </div>
      )}
    </motion.section>
  );
}

function SessionCard({ session, index }: { session: SessionSummary; index: number }) {
  const [confirming, setConfirming] = useState(false);
  const queryClient = useQueryClient();

  const deleteMut = useMutation({
    mutationFn: () => deleteSession(session.id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["sessions"] });
    },
    onError: () => setConfirming(false),
  });

  function startDelete(e: React.MouseEvent) {
    e.preventDefault();
    e.stopPropagation();
    if (!confirming) {
      setConfirming(true);
      setTimeout(() => setConfirming(false), 3000);
    } else {
      deleteMut.mutate();
    }
  }

  function abortDelete(e: React.MouseEvent) {
    e.preventDefault();
    e.stopPropagation();
    setConfirming(false);
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, scale: 0.96 }}
      transition={{ duration: 0.3, delay: index * 0.04 }}
      className="relative group"
    >
      <Link
        to={`/chat/${session.id}`}
        className="block p-4 border border-ink/15 hover:border-ink/45 hover:bg-ink/[0.02] transition-colors"
      >
        <div className="font-sans font-medium text-[14px] text-ink truncate pr-8">
          {session.name}
        </div>
        <div className="mt-2 font-mono text-[10px] tracking-[0.16em] uppercase text-brown flex items-center gap-2 flex-wrap">
          <span className="truncate">{shortModel(session.model_id)}</span>
          <span className="text-brown-soft/40">·</span>
          <span className="truncate">{session.database_id}</span>
        </div>
        <div className="mt-2 font-mono text-[10px] text-brown-soft border-t border-ink/10 pt-2">
          {timeAgo(session.updated_at)}
        </div>
      </Link>

      <div className={clsx(
        "absolute top-2 right-2 flex items-center gap-1 transition-opacity",
        confirming ? "opacity-100" : "opacity-0 group-hover:opacity-100",
      )}>
        {confirming ? (
          <>
            <button
              type="button"
              onClick={startDelete}
              disabled={deleteMut.isPending}
              className={clsx(
                "px-2 py-[2px] border border-oxblood bg-oxblood text-paper",
                "font-mono text-[9px] tracking-[0.18em] uppercase",
                "hover:bg-oxblood/85 transition-colors",
                deleteMut.isPending && "opacity-50 cursor-wait",
              )}
            >
              {deleteMut.isPending ? "…" : "✓ confirm"}
            </button>
            <button
              type="button"
              onClick={abortDelete}
              className="px-2 py-[2px] border border-ink/40 bg-paper text-ink-soft hover:border-ink hover:text-ink font-mono text-[9px] tracking-[0.18em] uppercase transition-colors"
            >
              cancel
            </button>
          </>
        ) : (
          <button
            type="button"
            onClick={startDelete}
            aria-label="delete session"
            className="w-6 h-6 flex items-center justify-center border border-ink/30 bg-paper hover:border-oxblood hover:text-oxblood text-brown text-[12px] transition-colors"
          >
            ×
          </button>
        )}
      </div>
    </motion.div>
  );
}
