export interface ModelInfo {
  id: string;
  name: string;
  size_gb: number;
  default_prompt_style: string;
  supports_thinking: boolean;
  tag: string | null;
}

export interface DatabaseSummary {
  id: string;
  name: string;
  type: "bird" | "user";
  table_count: number;
  size_mb: number | null;
}

export interface DatabaseDetail extends DatabaseSummary {
  tables: string[];
}

export interface AugmentationOptions {
  self_correct?: boolean;
  few_shot_k?: number;
  schema_link_model?: string | null;
  sql_repair?: boolean;
  n_samples?: number;
  temperature?: number | null;
}

export interface SessionCreate {
  name?: string | null;
  model_id: string;
  database_id: string;
  prompt_id?: string | null;
  style_override?: string | null;
  augmentations?: AugmentationOptions | null;
}

export interface SessionSummary {
  id: string;
  name: string;
  model_id: string;
  database_id: string;
  prompt_id: string | null;
  style_override: string | null;
  augmentations: AugmentationOptions | null;
  created_at: string;
  updated_at: string;
}

export interface AugmentationsApplied {
  style_used: string;
  self_correct: boolean;
  self_correct_triggered?: boolean;
  self_correct_fixed?: boolean;
  few_shot_k: number;
  few_shot_examples_injected?: number;
  schema_linker: string | null;
  schema_linker_filtered_tables?: number;
  sql_repair: boolean;
  sql_repair_changed?: boolean;
  n_samples: number;
  temperature: number;
}

export interface TimingBreakdown {
  total_s: number;
  schema_link_s?: number;
  generation_s?: number;
  execution_s?: number;
  summary_s?: number;
}

export interface MessageSummary {
  id: string;
  session_id: string;
  question: string;
  sql_generated: string | null;
  sql_executed: string | null;
  result_columns: string[];
  result_rows: (string | number | null)[][];
  result_row_count: number;
  result_truncated: boolean;
  natural_answer: string | null;
  applied: AugmentationsApplied | null;
  error: string | null;
  error_explanation: string | null;
  blocked_reason: string | null;
  created_at: string;
}

export interface SessionDetail extends SessionSummary {
  messages: MessageSummary[];
}

export interface ChatRequest {
  question: string;
  model_id: string;
  database_id: string;
  session_id?: string | null;
  use_context?: boolean;
  context_turns?: number;
  style_override?: string | null;
  augmentations?: AugmentationOptions | null;
  evidence?: string | null;
}

export interface ChatResponse {
  message_id: string | null;
  session_id: string | null;
  sql_generated: string;
  sql_executed: string;
  result_columns: string[];
  result_rows: (string | number | null)[][];
  result_row_count: number;
  result_truncated: boolean;
  natural_answer: string;
  applied: AugmentationsApplied;
  timing: TimingBreakdown;
  error: string | null;
  error_explanation?: string | null;
  blocked_reason: string | null;
}

export interface EvalRunRequest {
  model_id: string;
  database_id: string;
  difficulty_filter?: string | null;
  limit?: number | null;
  style_override?: string | null;
  augmentations?: AugmentationOptions;
}

export interface DifficultyStats {
  correct: number;
  total: number;
  pct: number;
}

export interface EvalRunSummary {
  id: string;
  model_id: string;
  database_id: string;
  status: "queued" | "running" | "complete" | "cancelled" | "failed";
  total_questions: number | null;
  current_question: number | null;
  correct: number | null;
  accuracy: number | null;
  started_at: string | null;
  completed_at: string | null;
  flags: Record<string, unknown> | null;
}

export interface EvalRunDetail extends EvalRunSummary {
  result_file_path: string | null;
  difficulty_breakdown: Record<string, DifficultyStats> | null;
  avg_time_s: number | null;
  errors: number | null;
  per_question: Array<{
    question_id: number;
    difficulty: string;
    question: string;
    gold_sql: string;
    pred_sql: string;
    correct: boolean;
    error: string | null;
    elapsed_s: number;
  }> | null;
}
