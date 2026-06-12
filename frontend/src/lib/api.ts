import axios from "axios";
import type {
  ModelInfo, DatabaseSummary, DatabaseDetail,
  SessionCreate, SessionSummary, SessionDetail,
  AugmentationOptions, ChatResponse,
  EvalRunRequest, EvalRunSummary, EvalRunDetail,
} from "./types";

export interface DatabaseSchemaResponse {
  db_id: string;
  name: string;
  type: string;
  tables: Array<{
    name: string;
    columns: Array<{
      name: string;
      type: string;
      is_primary_key: boolean;
      is_foreign_key: boolean;
      references: string | null;
    }>;
    primary_keys: string[];
    foreign_keys: Array<{ from_column: string; to_table: string; to_column: string }>;
  }>;
}

export interface BookmarkInfo {
  id: string;
  name: string;
  message_id: string | null;
  session_id: string | null;
  tags: string[];
  created_at: string;
}

export const api = axios.create({
  baseURL: "",
  timeout: 30000,
});

export async function listModels(): Promise<ModelInfo[]> {
  const r = await api.get<{ models: ModelInfo[]; total: number }>("/api/models");
  return r.data.models;
}

export async function listDatabases(): Promise<DatabaseSummary[]> {
  const r = await api.get<{ databases: DatabaseSummary[]; total: number }>("/api/databases");
  return r.data.databases;
}

export async function createSession(req: SessionCreate): Promise<SessionSummary> {
  const r = await api.post<SessionSummary>("/api/sessions", req);
  return r.data;
}

export async function listSessions(limit = 50): Promise<SessionSummary[]> {
  const r = await api.get<{ sessions: SessionSummary[]; total: number }>(
    "/api/sessions",
    { params: { limit } },
  );
  return r.data.sessions;
}

export async function getSession(id: string): Promise<SessionDetail> {
  const r = await api.get<SessionDetail>(`/api/sessions/${encodeURIComponent(id)}`);
  return r.data;
}

export async function deleteSession(id: string): Promise<void> {
  await api.delete(`/api/sessions/${encodeURIComponent(id)}`);
}

export type TrainingExportFormat = "chatml" | "alpaca" | "bird" | "raw";

export async function exportSessionAsTraining(
  session_id: string,
  format: TrainingExportFormat,
): Promise<{ blob: Blob; filename: string; examples: number }> {
  const r = await api.get(
    `/api/sessions/${encodeURIComponent(session_id)}/export`,
    { params: { format }, responseType: "blob" },
  );
  const cd: string | undefined = r.headers["content-disposition"];
  const match = cd ? /filename="([^"]+)"/.exec(cd) : null;
  const filename = match ? match[1] : `${session_id}-${format}.jsonl`;
  const examples = Number(r.headers["x-inkling-examples"] ?? 0);
  return { blob: r.data, filename, examples };
}

export async function getDatabaseSchema(db_id: string): Promise<DatabaseSchemaResponse> {
  const r = await api.get<DatabaseSchemaResponse>(
    `/api/databases/${encodeURIComponent(db_id)}/schema`,
  );
  return r.data;
}

export interface TablePreviewResponse {
  db_id: string;
  table: string;
  columns: string[];
  rows: Array<Array<string | number | boolean | null>>;
  row_count_returned: number;
  total_row_count: number | null;
}

export async function previewTable(
  db_id: string,
  table: string,
  opts: { limit?: number; include_total?: boolean } = {},
): Promise<TablePreviewResponse> {
  const r = await api.get<TablePreviewResponse>(
    `/api/databases/${encodeURIComponent(db_id)}/tables/${encodeURIComponent(table)}/preview`,
    { params: { limit: opts.limit ?? 10, include_total: opts.include_total ?? true } },
  );
  return r.data;
}

export async function regenerateMessage(
  message_id: string,
  overrides?: { augmentations?: AugmentationOptions; use_context?: boolean },
): Promise<ChatResponse> {
  const r = await api.post<ChatResponse>(
    `/api/chat/regenerate/${encodeURIComponent(message_id)}`,
    overrides ?? {},
  );
  return r.data;
}

export async function listBookmarks(opts: { session_id?: string; message_id?: string } = {}): Promise<BookmarkInfo[]> {
  const r = await api.get<{ bookmarks: BookmarkInfo[]; total: number }>(
    "/api/bookmarks",
    { params: opts },
  );
  return r.data.bookmarks;
}

export async function createBookmark(req: {
  name: string;
  message_id?: string;
  session_id?: string;
  tags?: string[];
}): Promise<BookmarkInfo> {
  const r = await api.post<BookmarkInfo>("/api/bookmarks", req);
  return r.data;
}

export async function deleteBookmark(id: string): Promise<void> {
  await api.delete(`/api/bookmarks/${encodeURIComponent(id)}`);
}

export async function listEvalRuns(limit = 50): Promise<EvalRunSummary[]> {
  const r = await api.get<{ runs: EvalRunSummary[]; total: number }>(
    "/api/eval/runs", { params: { limit } },
  );
  return r.data.runs;
}

export async function getEvalRun(id: string): Promise<EvalRunDetail> {
  const r = await api.get<EvalRunDetail>(`/api/eval/runs/${encodeURIComponent(id)}`);
  return r.data;
}

export async function startEvalRun(req: EvalRunRequest): Promise<EvalRunSummary> {
  const r = await api.post<EvalRunSummary>("/api/eval/runs", req);
  return r.data;
}

export async function deleteEvalRun(id: string): Promise<void> {
  await api.delete(`/api/eval/runs/${encodeURIComponent(id)}`);
}

export interface EvalPreview {
  db_id: string;
  total: number;
  by_difficulty: Record<string, number>;
}

export async function evalPreview(
  db_id: string, difficulty_filter?: string,
): Promise<EvalPreview> {
  const r = await api.get<EvalPreview>("/api/eval/preview", {
    params: { db_id, difficulty_filter },
  });
  return r.data;
}

export async function uploadDatabase(
  file: File,
  opts: {
    replace?: boolean;
    onProgress?: (pct: number) => void;
    signal?: AbortSignal;
  } = {},
): Promise<DatabaseDetail> {
  const formData = new FormData();
  formData.append("file", file);
  if (opts.replace) formData.append("replace", "true");
  const r = await api.post<DatabaseDetail>("/api/databases/upload", formData, {
    signal: opts.signal,
    onUploadProgress: (evt) => {
      if (evt.total && opts.onProgress) {
        opts.onProgress(Math.round((evt.loaded / evt.total) * 100));
      }
    },
  });
  return r.data;
}

export async function deleteDatabase(db_id: string): Promise<void> {
  await api.delete(`/api/databases/${encodeURIComponent(db_id)}`);
}
