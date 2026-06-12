import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { motion, AnimatePresence } from "framer-motion";
import clsx from "clsx";
import { getDatabaseSchema, previewTable } from "@/lib/api";
import { Pill } from "@/components/ui/Pill";

export function SchemaPanel({ dbId }: { dbId: string }) {
  const [open, setOpen] = useState(false);
  const { data, isLoading, isError } = useQuery({
    queryKey: ["schema", dbId],
    queryFn: () => getDatabaseSchema(dbId),
    enabled: open,
  });

  return (
    <div className="mb-10">
      <Pill
        onClick={() => setOpen((s) => !s)}
        size="sm"
        leadingIcon={<span>{open ? "▴" : "▾"}</span>}
      >
        {open ? "hide schema" : "show schema"}
      </Pill>

      <AnimatePresence initial={false}>
        {open && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: "auto" }}
            exit={{ opacity: 0, height: 0 }}
            transition={{ duration: 0.25 }}
            className="overflow-hidden"
          >
            <div className="mt-4 border border-ink/15 p-5 bg-ink/[0.015]">
              {isLoading && (
                <div className="font-mono text-[11px] tracking-[0.2em] uppercase text-brown">
                  loading schema…
                </div>
              )}
              {isError && (
                <div className="font-mono text-[11px] text-oxblood">
                  · couldn't load schema
                </div>
              )}
              {data && (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-x-10 gap-y-6">
                  {data.tables.map((t) => (
                    <TableBlock key={t.name} dbId={dbId} table={t} />
                  ))}
                </div>
              )}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

function TableBlock({ dbId, table }: {
  dbId: string;
  table: {
    name: string;
    columns: Array<{
      name: string; type: string;
      is_primary_key: boolean; is_foreign_key: boolean;
      references: string | null;
    }>;
  }
}) {
  const [showPreview, setShowPreview] = useState(false);

  return (
    <div>
      <div className="flex items-baseline justify-between border-b border-ink/15 pb-1.5 mb-2">
        <span className="font-mono text-[12px] tracking-[0.06em] text-ink">
          {table.name}
        </span>
        <div className="flex items-baseline gap-3">
          <button
            type="button"
            onClick={() => setShowPreview((s) => !s)}
            className="font-mono text-[9px] tracking-[0.22em] uppercase text-brown hover:text-oxblood transition-colors"
          >
            {showPreview ? "hide rows" : "preview rows"}
          </button>
          <span className="font-mono text-[10px] tracking-[0.18em] uppercase text-brown-soft">
            {table.columns.length} cols
          </span>
        </div>
      </div>
      <div className="space-y-[3px]">
        {table.columns.map((c) => (
          <div key={c.name} className="flex items-baseline gap-2 font-mono text-[11.5px]">
            <span className={clsx(
              "w-6 text-[9px] tracking-[0.18em] uppercase flex-shrink-0",
              c.is_primary_key  ? "text-oxblood font-medium"
              : c.is_foreign_key ? "text-stamp font-medium"
                                 : "text-transparent",
            )}>
              {c.is_primary_key ? "pk" : c.is_foreign_key ? "fk" : ""}
            </span>
            <span className="text-ink truncate">{c.name}</span>
            <span className="text-brown-soft text-[10px] ml-auto flex-shrink-0">
              {c.type.toLowerCase()}
            </span>
          </div>
        ))}
      </div>

      <AnimatePresence initial={false}>
        {showPreview && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: "auto" }}
            exit={{ opacity: 0, height: 0 }}
            transition={{ duration: 0.2 }}
            className="overflow-hidden"
          >
            <TablePreview dbId={dbId} table={table.name} />
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

function TablePreview({ dbId, table }: { dbId: string; table: string }) {
  const { data, isLoading, isError, error } = useQuery({
    queryKey: ["table-preview", dbId, table],
    queryFn: () => previewTable(dbId, table, { limit: 10, include_total: true }),
    staleTime: 60_000,
  });

  if (isLoading) {
    return (
      <div className="mt-3 font-mono text-[10px] tracking-[0.2em] uppercase text-brown">
        loading rows…
      </div>
    );
  }
  if (isError) {
    return (
      <div className="mt-3 font-mono text-[10px] text-oxblood">
        · couldn't load rows{error instanceof Error ? `: ${error.message}` : ""}
      </div>
    );
  }
  if (!data) return null;

  if (data.rows.length === 0) {
    return (
      <div className="mt-3 font-mono text-[10px] tracking-[0.2em] uppercase text-brown-soft">
        (table is empty)
      </div>
    );
  }

  return (
    <div className="mt-3 border-t border-ink/10 pt-3">
      <div className="overflow-x-auto">
        <table className="w-full font-mono text-[10.5px] text-ink">
          <thead>
            <tr className="border-b border-ink/15">
              {data.columns.map((c) => (
                <th
                  key={c}
                  className="px-2 py-1 text-left font-normal tracking-[0.06em] text-brown whitespace-nowrap"
                >
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.rows.map((row, i) => (
              <tr key={i} className="border-b border-ink/5 last:border-b-0">
                {row.map((v, j) => (
                  <td
                    key={j}
                    className={clsx(
                      "px-2 py-1 align-top whitespace-nowrap max-w-[20ch] truncate",
                      v === null && "text-brown-soft italic",
                    )}
                    title={v === null ? "NULL" : String(v)}
                  >
                    {v === null ? "NULL" : String(v)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="mt-2 font-mono text-[9px] tracking-[0.22em] uppercase text-brown-soft">
        showing {data.row_count_returned}
        {data.total_row_count != null ? ` of ${data.total_row_count.toLocaleString()}` : ""} rows
      </div>
    </div>
  );
}
