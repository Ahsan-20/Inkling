export type CsvCell = string | number | boolean | null | undefined;

function escapeCell(v: CsvCell): string {
  if (v === null || v === undefined) return "";
  const s = typeof v === "boolean" ? (v ? "true" : "false") : String(v);
  if (s.includes(",") || s.includes('"') || s.includes("\n") || s.includes("\r")) {
    return '"' + s.replace(/"/g, '""') + '"';
  }
  return s;
}

export function rowsToCsv(columns: string[], rows: CsvCell[][]): string {
  const header = columns.map(escapeCell).join(",");
  const lines = rows.map((row) => row.map(escapeCell).join(","));
  return [header, ...lines].join("\r\n");
}

export function downloadCsv(filename: string, columns: string[], rows: CsvCell[][]): void {
  try {
    const csv = rowsToCsv(columns, rows);
    const BOM = "\uFEFF";
    const blob = new Blob([BOM + csv], { type: "text/csv;charset=utf-8;" });

    // Sanitize filename
    const safeName = filename.replace(/[^a-zA-Z0-9_\-]/g, "_");
    const fullName = safeName.endsWith(".csv") ? safeName : `${safeName}.csv`;

    // Try navigator.msSaveBlob for older Edge/IE
    if (typeof (navigator as any).msSaveBlob === "function") {
      (navigator as any).msSaveBlob(blob, fullName);
      return;
    }

    // Standard approach
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.setAttribute("href", url);
    link.setAttribute("download", fullName);
    link.style.visibility = "hidden";
    link.style.position = "absolute";
    link.style.left = "-9999px";
    document.body.appendChild(link);
    link.click();

    // Cleanup after delay
    window.setTimeout(() => {
      document.body.removeChild(link);
      URL.revokeObjectURL(url);
    }, 500);
  } catch (err) {
    console.error("CSV download failed:", err);
    alert("Failed to download CSV. Check the browser console for details.");
  }
}

export function safeFilenameSlug(s: string, max = 40): string {
  return s
    .toLowerCase()
    .replace(/[^a-z0-9_-]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, max) || "export";
}
