import { useRef, useState } from "react";
import { motion } from "framer-motion";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import axios from "axios";
import { uploadDatabase } from "@/lib/api";
import type { DatabaseDetail } from "@/lib/types";
import { Pill } from "@/components/ui/Pill";

const MAX_BYTES = 200 * 1024 * 1024;
const ACCEPT = ".sqlite,.db";

type Stage = "idle" | "uploading" | "processing" | "done" | "error" | "cancelled";

export function UploadPanel({
  onUploaded,
}: {
  onUploaded: (db: DatabaseDetail) => void;
}) {
  const [draggingOver, setDraggingOver] = useState(false);
  const [progress, setProgress] = useState(0);
  const [stage, setStage] = useState<Stage>("idle");
  const [filename, setFilename] = useState<string | null>(null);
  const [validationError, setValidationError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const abortRef = useRef<AbortController | null>(null);
  const queryClient = useQueryClient();

  const uploadMutation = useMutation({
    mutationFn: (file: File) => {
      const controller = new AbortController();
      abortRef.current = controller;
      return uploadDatabase(file, {
        signal: controller.signal,
        onProgress: (pct) => {
          setProgress(pct);
          if (pct >= 100) setStage("processing");
        },
      });
    },
    onSuccess: (db) => {
      queryClient.invalidateQueries({ queryKey: ["databases"] });
      setStage("done");
      onUploaded(db);
      abortRef.current = null;
      setTimeout(() => {
        setStage("idle");
        setProgress(0);
        setFilename(null);
      }, 1200);
    },
    onError: (err) => {
      if (axios.isCancel(err) || (err as Error)?.name === "CanceledError") {
        setStage("cancelled");
        setTimeout(() => {
          setStage("idle");
          setProgress(0);
          setFilename(null);
        }, 1500);
      } else {
        setStage("error");
      }
      abortRef.current = null;
    },
  });

  function validateAndUpload(file: File) {
    setValidationError(null);
    const name = file.name.toLowerCase();
    if (!name.endsWith(".sqlite") && !name.endsWith(".db")) {
      setValidationError("Only .sqlite or .db files are accepted.");
      return;
    }
    if (file.size > MAX_BYTES) {
      setValidationError(`File is ${(file.size / 1024 / 1024).toFixed(1)} MB — limit is 200 MB.`);
      return;
    }
    if (file.size < 100) {
      setValidationError("File is too small to be a valid SQLite database.");
      return;
    }
    setFilename(file.name);
    setProgress(0);
    setStage("uploading");
    uploadMutation.mutate(file);
  }

  function handleCancel() {
    abortRef.current?.abort();
  }

  function handlePicked(e: React.ChangeEvent<HTMLInputElement>) {
    const f = e.target.files?.[0];
    if (f) validateAndUpload(f);
    e.target.value = "";
  }

  function handleDrop(e: React.DragEvent<HTMLLabelElement>) {
    e.preventDefault();
    setDraggingOver(false);
    const f = e.dataTransfer.files?.[0];
    if (f) validateAndUpload(f);
  }

  const uploadError =
    uploadMutation.error && axios.isAxiosError(uploadMutation.error)
      ? (uploadMutation.error.response?.data as { detail?: string } | undefined)?.detail
        ?? uploadMutation.error.message
      : uploadMutation.error instanceof Error
        ? uploadMutation.error.message
        : null;

  const errorToShow = validationError ?? (stage === "error" ? uploadError : null);
  const isPending = stage === "uploading" || stage === "processing";

  return (
    <div className="max-w-[760px]">
      <div className="font-mono text-[10px] tracking-[0.22em] uppercase text-brown-soft mb-2">
        or use your own data
      </div>

      <input
        ref={fileInputRef}
        type="file"
        accept={ACCEPT}
        className="hidden"
        onChange={handlePicked}
      />

      {!isPending && stage !== "done" && stage !== "cancelled" && (
        <label
          onClick={() => fileInputRef.current?.click()}
          onDragOver={(e) => { e.preventDefault(); setDraggingOver(true); }}
          onDragLeave={() => setDraggingOver(false)}
          onDrop={handleDrop}
          className={clsx(
            "block cursor-pointer border-2 border-dashed py-7 px-6 text-center transition-colors",
            draggingOver
              ? "border-oxblood bg-oxblood/[0.04]"
              : "border-ink/25 hover:border-ink/50 bg-ink/[0.015]",
          )}
        >
          <div className="font-sans text-[14.5px] text-ink mb-1.5">
            {draggingOver ? "release to upload" : "Drop a SQLite file here, or click to browse"}
          </div>
          <div className="font-mono text-[10px] tracking-[0.18em] uppercase text-brown-soft">
            .sqlite · .db · max 200 mb · auto-extracts example values + foreign keys
          </div>
        </label>
      )}

      {isPending && (
        <div className="border border-ink/25 p-6 bg-ink/[0.015]">
          <div className="flex items-baseline justify-between gap-4 mb-3">
            <div className="font-mono text-[12px] text-ink truncate flex-1">
              {filename ?? "uploading…"}
            </div>
            <div className="flex items-center gap-3 flex-shrink-0">
              <span className="font-mono text-[10px] tracking-[0.2em] uppercase text-brown-soft">
                {stage === "uploading" ? `${progress}%` : "preparing"}
              </span>
              {stage === "uploading" && (
                <Pill onClick={handleCancel} size="xs" tone="ghost">
                  cancel
                </Pill>
              )}
            </div>
          </div>
          <div className="h-px bg-ink/15 relative overflow-hidden">
            <motion.div
              className="absolute inset-y-0 left-0 bg-oxblood"
              animate={{ width: stage === "processing" ? "100%" : `${progress}%` }}
              transition={{ duration: stage === "processing" ? 0.4 : 0.2 }}
            />
          </div>
          <div className="mt-3 grid grid-cols-3 gap-2 font-mono text-[10px] tracking-[0.16em] uppercase">
            <Step active={stage === "uploading"} done={stage === "processing"} label="upload" />
            <Step active={stage === "processing"} done={false} label="extract schema + samples" />
            <Step active={false} done={false} label="ready" />
          </div>
          {stage === "processing" && (
            <div className="mt-3 font-mono text-[10px] tracking-[0.18em] uppercase text-brown-soft">
              sampling values · inferring foreign keys · this can't be cancelled
            </div>
          )}
        </div>
      )}

      {stage === "done" && (
        <div className="border border-stamp/40 bg-stamp/[0.05] p-4 flex items-baseline justify-between gap-3">
          <div className="font-mono text-[12px] text-ink truncate">
            ✓ uploaded · {filename}
          </div>
          <div className="font-mono text-[10px] tracking-[0.18em] uppercase text-stamp">
            ready
          </div>
        </div>
      )}

      {stage === "cancelled" && (
        <div className="border border-ink/30 bg-ink/[0.02] p-4 font-mono text-[12px] text-brown">
          · upload cancelled · partial file was discarded
        </div>
      )}

      {errorToShow && (
        <div className="mt-3 font-mono text-[11.5px] text-oxblood">
          · {errorToShow}
        </div>
      )}
    </div>
  );
}

function Step({ active, done, label }: { active: boolean; done: boolean; label: string }) {
  return (
    <div className="flex items-center gap-2">
      <span className={clsx(
        "inline-block w-1.5 h-1.5 rounded-full",
        done    ? "bg-stamp"
        : active ? "bg-oxblood live-dot"
                 : "bg-brown-soft/40",
      )} />
      <span className={clsx(
        done    ? "text-brown"
        : active ? "text-ink"
                 : "text-brown-soft/60",
      )}>
        {label}
      </span>
    </div>
  );
}
