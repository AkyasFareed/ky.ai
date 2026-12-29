import { adminRequest, type AdminAuthCredentials } from "@/lib/adminReview";
import { appConfig } from "@/lib/config";

export interface StagingStatusBreakdown {
  pending: number;
  processing: number;
  correction_requested: number;
  approved: number;
  rejected: number;
}

export interface AdminStatsResponse {
  sources_total: number;
  sources_public_eligible: number;
  books_total: number;
  passages_total: number;
  passages_public_eligible: number;
  embeddings_total: number;
  staging_by_status: StagingStatusBreakdown;
  audit_events_total: number;
}

export interface DomainMetric {
  count: number;
  avg_latency_ms: number;
}

export interface AdminMetricsResponse {
  requests_total: number;
  errors_4xx: number;
  errors_5xx: number;
  auth_failures: number;
  rate_limited_total: number;
  timeouts_total: number;
  avg_latency_ms: number;
  domains: Record<string, DomainMetric>;
}

export interface EmbeddingSyncRequest {
  passage_ids?: string[] | null;
  force?: boolean;
  limit?: number;
}

export interface EmbeddingSyncResponse {
  model_name: string;
  model_version: string;
  dimensions: number;
  updated_count: number;
  skipped_count: number;
  failed_count: number;
}

function opsFetch<T>(
  path: string,
  auth: AdminAuthCredentials,
  options: RequestInit = {},
  baseUrl: string = appConfig.apiBaseUrl,
): Promise<T> {
  return adminRequest<T>(path, auth, options, baseUrl);
}

export async function fetchAdminStats(
  auth: AdminAuthCredentials,
  baseUrl: string = appConfig.apiBaseUrl,
): Promise<AdminStatsResponse> {
  return opsFetch<AdminStatsResponse>("/api/v1/admin/stats", auth, { method: "GET" }, baseUrl);
}

export async function fetchAdminMetrics(
  auth: AdminAuthCredentials,
  baseUrl: string = appConfig.apiBaseUrl,
): Promise<AdminMetricsResponse> {
  return opsFetch<AdminMetricsResponse>("/api/v1/admin/metrics", auth, { method: "GET" }, baseUrl);
}

export async function triggerEmbeddingSync(
  auth: AdminAuthCredentials,
  payload: EmbeddingSyncRequest = { force: false, limit: 50 },
  baseUrl: string = appConfig.apiBaseUrl,
): Promise<EmbeddingSyncResponse> {
  return opsFetch<EmbeddingSyncResponse>(
    "/api/v1/admin/ingestion/embeddings/sync",
    auth,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
    baseUrl,
  );
}

/* ------------------------------------------------------------------ */
/* Knowledge acquisition pipeline (owner dashboard)                    */
/* ------------------------------------------------------------------ */

export type LicensePolicy = "manual" | "classical_public_domain";

export interface AcquisitionJobCounts {
  queued: number;
  running: number;
  succeeded: number;
  failed: number;
  skipped: number;
}

export interface AcquisitionCounts {
  discovered_books: number;
  acquired_books: number;
  staged_passages: number;
  auto_checked_passages: number;
  scholar_reviewed_passages: number;
  public_passages: number;
  restricted_passages: number;
  quarantined_passages: number;
  embedded_passages: number;
  books_awaiting_license: number;
}

export interface AcquisitionBudget {
  connector: string;
  kind: "mcp_calls" | "embeddings";
  daily_limit: number;
  used_today: number;
}

export interface AcquisitionStatus {
  paused: boolean;
  paused_reason: string | null;
  paused_by: string | null;
  paused_at: string | null;
  license_policy: LicensePolicy;
  last_run_at: string | null;
  jobs: AcquisitionJobCounts;
  counts: AcquisitionCounts;
  budgets: AcquisitionBudget[];
}

export interface AcquisitionRunResult {
  processed: number;
  succeeded: number;
  failed: number;
  skipped: number;
  stopped_reason: string | null;
  /** True when the run stopped only at its own time/job limit and more work is queued. */
  more_work?: boolean;
  duration_ms: number;
}

export type CoverageStatus = "kosong" | "tipis" | "cukup";

export interface CoverageSubject {
  key: string;
  label_id: string;
  label_ar: string | null;
  public_passages: number;
  total_passages: number;
  books: number;
  status: CoverageStatus;
  last_acquired_at: string | null;
}

export interface AcquisitionJob {
  id: string;
  job_type: string;
  connector: string;
  subject_key: string | null;
  external_id: string | null;
  status: string;
  attempts: number;
  last_error: string | null;
  created_at: string;
  updated_at: string;
}

export interface QuarantineItem {
  staging_record_id: string;
  book_title: string | null;
  page_label: string | null;
  reasons: string[];
  created_at: string;
}

export interface AcquisitionBook {
  id: string;
  connector: string;
  external_book_id: string;
  title: string;
  author_name: string | null;
  author_death_year_hijri: number | null;
  license_status: string;
  license_evidence: string | null;
  passages_staged: number;
  passages_public: number;
}

export type BookLicenseDecision = "approved" | "restricted" | "rejected";

export interface Paged<T> {
  items: T[];
  total: number;
}

const ACQ = "/api/v1/admin/acquisition";

export function fetchAcquisitionStatus(
  auth: AdminAuthCredentials,
  baseUrl: string = appConfig.apiBaseUrl,
): Promise<AcquisitionStatus> {
  return opsFetch<AcquisitionStatus>(`${ACQ}/status`, auth, { method: "GET" }, baseUrl);
}

export function pauseAcquisition(
  auth: AdminAuthCredentials,
  reason: string,
  baseUrl: string = appConfig.apiBaseUrl,
): Promise<AcquisitionStatus> {
  return opsFetch<AcquisitionStatus>(
    `${ACQ}/pause`,
    auth,
    { method: "POST", body: JSON.stringify({ reason }) },
    baseUrl,
  );
}

export function resumeAcquisition(
  auth: AdminAuthCredentials,
  baseUrl: string = appConfig.apiBaseUrl,
): Promise<AcquisitionStatus> {
  return opsFetch<AcquisitionStatus>(
    `${ACQ}/resume`,
    auth,
    { method: "POST", body: JSON.stringify({}) },
    baseUrl,
  );
}

export function runAcquisitionNow(
  auth: AdminAuthCredentials,
  maxJobs: number = 10,
  baseUrl: string = appConfig.apiBaseUrl,
): Promise<AcquisitionRunResult> {
  return opsFetch<AcquisitionRunResult>(
    `${ACQ}/run`,
    auth,
    { method: "POST", body: JSON.stringify({ max_jobs: maxJobs }) },
    baseUrl,
  );
}

export function fetchCoverage(
  auth: AdminAuthCredentials,
  baseUrl: string = appConfig.apiBaseUrl,
): Promise<{ subjects: CoverageSubject[] }> {
  return opsFetch<{ subjects: CoverageSubject[] }>(`${ACQ}/coverage`, auth, { method: "GET" }, baseUrl);
}

export function fetchAcquisitionJobs(
  auth: AdminAuthCredentials,
  filters: { status?: string; limit?: number; offset?: number } = {},
  baseUrl: string = appConfig.apiBaseUrl,
): Promise<Paged<AcquisitionJob>> {
  const params = new URLSearchParams();
  if (filters.status) params.set("status", filters.status);
  if (filters.limit !== undefined) params.set("limit", String(filters.limit));
  if (filters.offset !== undefined) params.set("offset", String(filters.offset));
  const query = params.toString();
  return opsFetch<Paged<AcquisitionJob>>(
    `${ACQ}/jobs${query ? `?${query}` : ""}`,
    auth,
    { method: "GET" },
    baseUrl,
  );
}

export function fetchQuarantine(
  auth: AdminAuthCredentials,
  baseUrl: string = appConfig.apiBaseUrl,
): Promise<Paged<QuarantineItem>> {
  return opsFetch<Paged<QuarantineItem>>(`${ACQ}/quarantine`, auth, { method: "GET" }, baseUrl);
}

export function fetchAcquisitionBooks(
  auth: AdminAuthCredentials,
  licenseStatus: string = "pending",
  baseUrl: string = appConfig.apiBaseUrl,
): Promise<Paged<AcquisitionBook>> {
  return opsFetch<Paged<AcquisitionBook>>(
    `${ACQ}/books?license_status=${encodeURIComponent(licenseStatus)}`,
    auth,
    { method: "GET" },
    baseUrl,
  );
}

export function decideBookLicense(
  auth: AdminAuthCredentials,
  bookId: string,
  decision: BookLicenseDecision,
  evidence: string,
  baseUrl: string = appConfig.apiBaseUrl,
): Promise<AcquisitionBook> {
  return opsFetch<AcquisitionBook>(
    `${ACQ}/books/${encodeURIComponent(bookId)}/license`,
    auth,
    { method: "POST", body: JSON.stringify({ decision, evidence }) },
    baseUrl,
  );
}

/* ------------------------------------------------------------------ */
/* LLM (Gemini) usage                                                   */
/* ------------------------------------------------------------------ */

export interface LlmUsageDay {
  date: string;
  requests: number;
  input_tokens: number;
  output_tokens: number;
  estimated_cost_usd: number | null;
}

export interface LlmUsageResponse {
  today: {
    requests: number;
    input_tokens: number;
    output_tokens: number;
    estimated_cost_usd: number | null;
    cache_hits: number;
    errors: number;
  };
  last_7_days: LlmUsageDay[];
  models: { answer_model: string; embedding_model: string };
  daily_request_budget: number | null;
}

export interface LlmModelsResponse {
  configured: Record<string, unknown>;
  available: Record<string, unknown>;
  checked_at: string | null;
  error: string | null;
}

export function fetchLlmUsage(
  auth: AdminAuthCredentials,
  baseUrl: string = appConfig.apiBaseUrl,
): Promise<LlmUsageResponse> {
  return opsFetch<LlmUsageResponse>("/api/v1/admin/llm/usage", auth, { method: "GET" }, baseUrl);
}

export function fetchLlmModels(
  auth: AdminAuthCredentials,
  baseUrl: string = appConfig.apiBaseUrl,
): Promise<LlmModelsResponse> {
  return opsFetch<LlmModelsResponse>("/api/v1/admin/llm/models", auth, { method: "GET" }, baseUrl);
}

/** "Biaya: belum diatur" when the backend has no price table configured. */
export function formatCostUsd(cost: number | null | undefined): string {
  if (cost === null || cost === undefined) return "Biaya: belum diatur";
  return `Biaya: US$ ${cost.toFixed(cost < 1 ? 4 : 2)}`;
}
