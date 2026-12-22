import { appConfig } from "@/lib/config";

export type AdminAuthMode = "bearer" | "api_key";

export interface AdminAuthCredentials {
  mode: AdminAuthMode;
  token: string;
}

export type StagingStatus =
  | "pending"
  | "processing"
  | "correction_requested"
  | "approved"
  | "rejected";

export type LicenseStatus = "pending" | "approved" | "restricted" | "rejected";

export type SourceType =
  | "classical_book"
  | "institutional_fatwa"
  | "bahtsul_masail"
  | "scholarly_article"
  | "research_publication"
  | "other_approved";

export type AdminMadhhab =
  | "shafii"
  | "hanafi"
  | "maliki"
  | "hanbali"
  | "comparative"
  | "general";

export type StagingDecision = "approved" | "rejected" | "correction_requested";

export interface StagingRecord {
  id: string;
  provider: string;
  source_type: SourceType;
  staging_status: StagingStatus;

  source_metadata_verified: boolean;
  text_transcription_verified: boolean;
  translation_verified: boolean;
  scholarly_attribution_verified: boolean;

  license_status: LicenseStatus;
  license_evidence: string | null;
  metadata_only: boolean;

  original_arabic_text: string;
  normalized_search_text: string;
  footnotes_text: string | null;
  indonesian_translation: string | null;

  book_title_arabic: string | null;
  book_title_latin: string | null;
  author_name: string | null;
  edition_identifier: string | null;
  publisher: string | null;
  publication_year: number | null;
  volume_number: number | null;
  printed_page_label: string | null;
  page_numbers_json: number[] | null;

  document_storage_uri: string | null;
  document_mime_type: string | null;
  document_checksum_sha256: string | null;
  locator_type: string | null;
  locator_value: string | null;
  madhhab: AdminMadhhab | null;

  external_source_url: string | null;
  external_reference_id: string | null;
  mcp_tool_name: string | null;
  retrieved_at: string | null;
  content_hash: string;
  dedup_key: string;
  validation_errors_json: string[] | null;
  last_error: string | null;
  correction_notes?: string | null;
  retry_count: number;
  imported_passage_id: string | null;
  imported_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface StagingRecordListResponse {
  items: StagingRecord[];
  total: number;
  limit: number;
  offset: number;
}

export interface StagingListFilters {
  staging_status?: StagingStatus | "";
  license_status?: LicenseStatus | "";
  source_type?: SourceType | "";
  limit?: number;
  offset?: number;
}

export interface StagingValidationUpdatePayload {
  source_metadata_verified?: boolean;
  text_transcription_verified?: boolean;
  translation_verified?: boolean;
  scholarly_attribution_verified?: boolean;
  license_status?: LicenseStatus;
  license_evidence?: string | null;
  indonesian_translation?: string | null;
  book_title_arabic?: string | null;
  book_title_latin?: string | null;
  author_name?: string | null;
  edition_identifier?: string | null;
  publisher?: string | null;
  volume_number?: number | null;
  printed_page_label?: string | null;
  madhhab?: AdminMadhhab | null;
}

export interface StagingDecisionPayload {
  decision: StagingDecision;
  notes?: string;
}

export interface ImportResultResponse {
  staging_record_id: string;
  source_id: string;
  book_id: string | null;
  edition_id: string | null;
  volume_id: string | null;
  page_ids: string[];
  document_id: string | null;
  passage_id: string;
  metadata_only: boolean;
  audit_event_type: string;
  details: Record<string, unknown>;
}

export interface AuditEventItem {
  id: string;
  event_type: string;
  actor_type: string;
  actor_id: string | null;
  resource_type: string;
  resource_id: string | null;
  request_id: string | null;
  payload: Record<string, unknown> | null;
  created_at: string;
}

export interface AuditEventListResponse {
  items: AuditEventItem[];
}

export interface ShamelaSearchPayload {
  keywords: string[];
  book_queries?: string[];
  author_queries?: string[];
  difficulty?: "easy" | "medium" | "hard";
  stage_results?: boolean;
}

export interface ShamelaSearchResponse {
  discovered_tool: string;
  results_count: number;
  staged_new_count: number;
  staged_duplicate_count: number;
  records: Array<Record<string, unknown>>;
  staged_record_ids: string[];
}

export class AdminApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "AdminApiError";
    this.status = status;
  }
}

export const STAGING_STATUS_OPTIONS: ReadonlyArray<{ id: StagingStatus; label: string }> = [
  { id: "pending", label: "Pending" },
  { id: "processing", label: "Processing" },
  { id: "correction_requested", label: "Correction Requested" },
  { id: "approved", label: "Approved" },
  { id: "rejected", label: "Rejected" },
];

export const LICENSE_STATUS_OPTIONS: ReadonlyArray<{ id: LicenseStatus; label: string }> = [
  { id: "pending", label: "Pending" },
  { id: "approved", label: "Approved" },
  { id: "restricted", label: "Restricted" },
  { id: "rejected", label: "Rejected" },
];

export const SOURCE_TYPE_OPTIONS: ReadonlyArray<{ id: SourceType; label: string }> = [
  { id: "classical_book", label: "Classical Book" },
  { id: "institutional_fatwa", label: "Institutional Fatwa" },
  { id: "bahtsul_masail", label: "Bahtsul Masail" },
  { id: "scholarly_article", label: "Scholarly Article" },
  { id: "research_publication", label: "Research Publication" },
  { id: "other_approved", label: "Other Approved" },
];

export const ADMIN_MADHHAB_OPTIONS: ReadonlyArray<{ id: AdminMadhhab; label: string }> = [
  { id: "shafii", label: "Shafi'i" },
  { id: "hanafi", label: "Hanafi" },
  { id: "maliki", label: "Maliki" },
  { id: "hanbali", label: "Hanbali" },
  { id: "comparative", label: "Comparative" },
  { id: "general", label: "General" },
];

function buildAuthHeaders(auth: AdminAuthCredentials | string): Record<string, string> {
  if (typeof auth === "string") {
    return { "X-Admin-API-Key": auth };
  }
  if (auth.mode === "bearer") {
    return { Authorization: `Bearer ${auth.token}` };
  }
  return { "X-Admin-API-Key": auth.token };
}

async function adminFetch<T>(
  path: string,
  auth: AdminAuthCredentials | string,
  options: RequestInit = {},
  baseUrl: string = appConfig.apiBaseUrl,
): Promise<T> {
  const normalizedBase = baseUrl.replace(/\/+$/, "");
  const headers: Record<string, string> = {
    Accept: "application/json",
    ...buildAuthHeaders(auth),
  };
  if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
  }

  const response = await fetch(`${normalizedBase}${path}`, {
    ...options,
    headers: {
      ...headers,
      ...(options.headers as Record<string, string> | undefined),
    },
    cache: "no-store",
  });

  if (!response.ok) {
    let detail = `Admin API request failed with status ${response.status}.`;
    try {
      const payload = (await response.json()) as { detail?: string; message?: string };
      if (typeof payload.detail === "string" && payload.detail.trim()) {
        detail = payload.detail;
      } else if (typeof payload.message === "string" && payload.message.trim()) {
        detail = payload.message;
      }
    } catch {
      // Non-JSON error body; keep status message.
    }
    throw new AdminApiError(detail, response.status);
  }

  return (await response.json()) as T;
}

export async function listStagingRecords(
  auth: AdminAuthCredentials | string,
  filters: StagingListFilters = {},
  baseUrl: string = appConfig.apiBaseUrl,
): Promise<StagingRecordListResponse> {
  const params = new URLSearchParams();
  if (filters.staging_status) params.set("staging_status", filters.staging_status);
  if (filters.license_status) params.set("license_status", filters.license_status);
  if (filters.source_type) params.set("source_type", filters.source_type);
  if (filters.limit !== undefined) params.set("limit", String(filters.limit));
  if (filters.offset !== undefined) params.set("offset", String(filters.offset));
  const query = params.toString();
  const path = `/api/v1/admin/ingestion/staging${query ? `?${query}` : ""}`;
  return adminFetch<StagingRecordListResponse>(path, auth, { method: "GET" }, baseUrl);
}

export async function getStagingRecord(
  auth: AdminAuthCredentials | string,
  recordId: string,
  baseUrl: string = appConfig.apiBaseUrl,
): Promise<StagingRecord> {
  return adminFetch<StagingRecord>(
    `/api/v1/admin/ingestion/staging/${encodeURIComponent(recordId)}`,
    auth,
    { method: "GET" },
    baseUrl,
  );
}

export async function updateStagingValidation(
  auth: AdminAuthCredentials | string,
  recordId: string,
  payload: StagingValidationUpdatePayload,
  baseUrl: string = appConfig.apiBaseUrl,
): Promise<StagingRecord> {
  return adminFetch<StagingRecord>(
    `/api/v1/admin/ingestion/staging/${encodeURIComponent(recordId)}/validation`,
    auth,
    {
      method: "PATCH",
      body: JSON.stringify(payload),
    },
    baseUrl,
  );
}

export async function decideStagingRecord(
  auth: AdminAuthCredentials | string,
  recordId: string,
  payload: StagingDecisionPayload,
  baseUrl: string = appConfig.apiBaseUrl,
): Promise<StagingRecord> {
  return adminFetch<StagingRecord>(
    `/api/v1/admin/ingestion/staging/${encodeURIComponent(recordId)}/decision`,
    auth,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
    baseUrl,
  );
}

export async function importStagingRecord(
  auth: AdminAuthCredentials | string,
  recordId: string,
  baseUrl: string = appConfig.apiBaseUrl,
): Promise<ImportResultResponse> {
  return adminFetch<ImportResultResponse>(
    `/api/v1/admin/ingestion/staging/${encodeURIComponent(recordId)}/import`,
    auth,
    { method: "POST" },
    baseUrl,
  );
}

export async function getStagingAuditHistory(
  auth: AdminAuthCredentials | string,
  recordId: string,
  baseUrl: string = appConfig.apiBaseUrl,
): Promise<AuditEventListResponse> {
  return adminFetch<AuditEventListResponse>(
    `/api/v1/admin/ingestion/staging/${encodeURIComponent(recordId)}/audit`,
    auth,
    { method: "GET" },
    baseUrl,
  );
}

export async function searchShamela(
  auth: AdminAuthCredentials | string,
  payload: ShamelaSearchPayload,
  baseUrl: string = appConfig.apiBaseUrl,
): Promise<ShamelaSearchResponse> {
  return adminFetch<ShamelaSearchResponse>(
    "/api/v1/admin/ingestion/shamela/search",
    auth,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
    baseUrl,
  );
}
