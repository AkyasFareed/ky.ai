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
  /** Actor ids (e.g. "reviewer:<uuid>") of who ticked each gate; resolve via the reviewer directory. */
  source_metadata_verified_by?: string | null;
  text_transcription_verified_by?: string | null;
  translation_verified_by?: string | null;
  scholarly_attribution_verified_by?: string | null;
  approved_by?: string | null;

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
  code: string | null;

  constructor(message: string, status: number, code: string | null = null) {
    super(message);
    this.name = "AdminApiError";
    this.status = status;
    this.code = code;
  }
}

/** Plain-language message shown when a server feature is not deployed yet (404/503). */
export const FEATURE_UNAVAILABLE_MESSAGE = "Fitur ini belum aktif di server.";

export function isFeatureUnavailable(error: unknown): boolean {
  return error instanceof AdminApiError && (error.status === 404 || error.status === 503);
}

/** Indonesian labels (blueprint §6.2) for queue filters and status badges. */
export const STAGING_STATUS_OPTIONS: ReadonlyArray<{ id: StagingStatus; label: string }> = [
  { id: "pending", label: "Belum diperiksa" },
  { id: "processing", label: "Sedang diproses" },
  { id: "correction_requested", label: "Perlu perbaikan" },
  { id: "approved", label: "Disetujui" },
  { id: "rejected", label: "Ditolak" },
];

/** The four plain filters shown above the reviewer queue. */
export const QUEUE_FILTER_OPTIONS: ReadonlyArray<{ id: StagingStatus; label: string }> = [
  { id: "pending", label: "Belum diperiksa" },
  { id: "correction_requested", label: "Perlu perbaikan" },
  { id: "approved", label: "Disetujui" },
  { id: "rejected", label: "Ditolak" },
];

export function stagingStatusLabel(status: string): string {
  return STAGING_STATUS_OPTIONS.find((option) => option.id === status)?.label ?? status;
}

export const LICENSE_STATUS_OPTIONS: ReadonlyArray<{ id: LicenseStatus; label: string }> = [
  { id: "pending", label: "Belum diputuskan" },
  { id: "approved", label: "Boleh ditampilkan ke publik" },
  { id: "restricted", label: "Dibatasi (hanya judul & rujukan)" },
  { id: "rejected", label: "Tidak boleh dipakai" },
];

export function licenseStatusLabel(status: string): string {
  return LICENSE_STATUS_OPTIONS.find((option) => option.id === status)?.label ?? status;
}

export const SOURCE_TYPE_OPTIONS: ReadonlyArray<{ id: SourceType; label: string }> = [
  { id: "classical_book", label: "Kitab klasik" },
  { id: "institutional_fatwa", label: "Fatwa lembaga" },
  { id: "bahtsul_masail", label: "Bahtsul Masail" },
  { id: "scholarly_article", label: "Artikel ilmiah" },
  { id: "research_publication", label: "Publikasi penelitian" },
  { id: "other_approved", label: "Sumber lain yang disetujui" },
];

export const ADMIN_MADHHAB_OPTIONS: ReadonlyArray<{ id: AdminMadhhab; label: string }> = [
  { id: "shafii", label: "Syafi'i" },
  { id: "hanafi", label: "Hanafi" },
  { id: "maliki", label: "Maliki" },
  { id: "hanbali", label: "Hanbali" },
  { id: "comparative", label: "Perbandingan madzhab" },
  { id: "general", label: "Umum" },
];

export function buildAuthHeaders(auth: AdminAuthCredentials | string): Record<string, string> {
  if (typeof auth === "string") {
    return { "X-Admin-API-Key": auth };
  }
  if (auth.mode === "bearer") {
    return { Authorization: `Bearer ${auth.token}` };
  }
  return { "X-Admin-API-Key": auth.token };
}

/** Extract a human message from the backend error envelope `{error:{code,message}}` or FastAPI `{detail}`. */
async function readErrorPayload(
  response: Response,
): Promise<{ message: string | null; code: string | null }> {
  try {
    const payload = (await response.json()) as {
      error?: { message?: unknown; code?: unknown };
      detail?: unknown;
      message?: unknown;
      code?: unknown;
    };
    const code =
      typeof payload?.error?.code === "string"
        ? payload.error.code
        : typeof payload?.code === "string"
          ? payload.code
          : null;
    if (typeof payload?.error?.message === "string" && payload.error.message.trim()) {
      return { message: payload.error.message, code };
    }
    if (typeof payload?.detail === "string" && payload.detail.trim()) {
      return { message: payload.detail, code };
    }
    if (Array.isArray(payload?.detail) && payload.detail.length > 0) {
      const first = payload.detail[0] as { msg?: unknown };
      if (typeof first?.msg === "string") return { message: first.msg, code };
    }
    if (typeof payload?.message === "string" && payload.message.trim()) {
      return { message: payload.message, code };
    }
    return { message: null, code };
  } catch {
    return { message: null, code: null };
  }
}

function defaultErrorMessage(status: number): string {
  if (status === 401) return "Sesi berakhir, silakan masuk lagi.";
  if (status === 403) return "Akun Anda tidak memiliki izin untuk tindakan ini.";
  if (status === 404 || status === 503) return FEATURE_UNAVAILABLE_MESSAGE;
  if (status === 409) return "Tindakan ini bertentangan dengan aturan pemeriksaan.";
  if (status === 422) return "Isian belum lengkap atau tidak valid.";
  return `Terjadi kesalahan di server (kode ${status}). Silakan coba lagi.`;
}

/**
 * Shared JSON request helper for all reviewer/owner screens.
 * `auth` may be null for public endpoints such as POST /auth/login.
 */
export async function adminRequest<T>(
  path: string,
  auth: AdminAuthCredentials | string | null,
  options: RequestInit = {},
  baseUrl: string = appConfig.apiBaseUrl,
): Promise<T> {
  const normalizedBase = baseUrl.replace(/\/+$/, "");
  const headers: Record<string, string> = {
    Accept: "application/json",
    ...(auth ? buildAuthHeaders(auth) : {}),
  };
  if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
  }

  let response: Response;
  try {
    response = await fetch(`${normalizedBase}${path}`, {
      ...options,
      headers: {
        ...headers,
        ...(options.headers as Record<string, string> | undefined),
      },
      cache: "no-store",
    });
  } catch {
    throw new AdminApiError(
      "Tidak dapat terhubung ke server. Periksa koneksi internet lalu coba lagi.",
      0,
      "network_error",
    );
  }

  if (!response.ok) {
    const { message, code } = await readErrorPayload(response);
    throw new AdminApiError(message ?? defaultErrorMessage(response.status), response.status, code);
  }

  return (await response.json()) as T;
}

function adminFetch<T>(
  path: string,
  auth: AdminAuthCredentials | string,
  options: RequestInit = {},
  baseUrl: string = appConfig.apiBaseUrl,
): Promise<T> {
  return adminRequest<T>(path, auth, options, baseUrl);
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

/* ------------------------------------------------------------------ */
/* Plain-language gate labels and audit history ("Riwayat pemeriksaan") */
/* ------------------------------------------------------------------ */

export type GateField =
  | "source_metadata_verified"
  | "text_transcription_verified"
  | "translation_verified"
  | "scholarly_attribution_verified";

export const GATE_LABELS: Record<GateField, string> = {
  text_transcription_verified: "Teks Arab sama persis dengan kitab",
  source_metadata_verified: "Judul, pengarang & halaman sudah benar",
  translation_verified: "Terjemahan sudah benar",
  scholarly_attribution_verified: "Isi hukum & penisbatan sudah diperiksa ulama",
};

/** Short noun used in "✔ {noun} diperiksa oleh {name}". */
export const GATE_SHORT_LABELS: Record<GateField, string> = {
  text_transcription_verified: "Teks Arab",
  source_metadata_verified: "Judul, pengarang & halaman",
  translation_verified: "Terjemahan",
  scholarly_attribution_verified: "Isi hukum & penisbatan",
};

const FIELD_LABELS: Record<string, string> = {
  ...GATE_LABELS,
  license_status: "izin tampil ke publik",
  license_evidence: "bukti izin",
  metadata_only: "mode hanya-rujukan",
  indonesian_translation: "terjemahan",
  book_title_arabic: "judul kitab (Arab)",
  book_title_latin: "judul kitab (Latin)",
  author_name: "nama pengarang",
  edition_identifier: "edisi",
  publisher: "penerbit",
  publication_year: "tahun terbit",
  volume_number: "nomor juz/jilid",
  printed_page_label: "halaman",
  page_numbers: "nomor halaman",
  locator_type: "jenis penanda halaman",
  locator_value: "penanda halaman",
  madhhab: "madzhab",
};

export function fieldLabel(field: string): string {
  return FIELD_LABELS[field] ?? field;
}

const AUDIT_EVENT_SENTENCES: Record<string, string> = {
  "ingestion.staged": "Kutipan dimasukkan ke daftar yang perlu diperiksa.",
  "ingestion.staging_created": "Kutipan dimasukkan ke daftar yang perlu diperiksa.",
  "ingestion.shamela_staged":
    "Kutipan diambil dari Maktabah Syamilah dan disimpan untuk diperiksa.",
  "ingestion.validation_updated": "Hasil pemeriksaan diperbarui.",
  "ingestion.staging_approved": "Kutipan disetujui untuk diterbitkan.",
  "ingestion.staging_rejected": "Kutipan ditolak.",
  "ingestion.staging_correction_requested": "Diminta perbaikan.",
  "ingestion.staging_pending": "Dikembalikan ke daftar belum diperiksa.",
  "ingestion.decision_recorded": "Keputusan pemeriksaan dicatat.",
  "ingestion.imported": "Kutipan diterbitkan ke perpustakaan publik.",
};

const DECISION_SENTENCES: Record<string, string> = {
  approved: "Keputusan: disetujui untuk diterbitkan.",
  rejected: "Keputusan: ditolak.",
  correction_requested: "Keputusan: diminta perbaikan.",
};

export interface AuditEventDescription {
  sentence: string;
  details: string[];
}

/** Turn an audit event into plain Indonesian sentences (no technical event names). */
export function describeAuditEvent(event: AuditEventItem): AuditEventDescription {
  const payload = (event.payload ?? {}) as Record<string, unknown>;
  const details: string[] = [];
  let sentence = AUDIT_EVENT_SENTENCES[event.event_type] ?? "Aktivitas lain tercatat.";

  if (event.event_type === "ingestion.decision_recorded" && typeof payload.decision === "string") {
    sentence = DECISION_SENTENCES[payload.decision] ?? sentence;
  }

  if (event.event_type === "ingestion.validation_updated") {
    const gates = payload.gates as Record<string, { verified?: boolean }> | undefined;
    const updated = Array.isArray(payload.updated_fields)
      ? (payload.updated_fields as unknown[]).filter((f): f is string => typeof f === "string")
      : [];
    const ticked = updated.filter((f) => f in GATE_LABELS && gates?.[f]?.verified);
    const unticked = updated.filter((f) => f in GATE_LABELS && gates && !gates[f]?.verified);
    const edited = updated.filter((f) => !(f in GATE_LABELS));
    ticked.forEach((f) => details.push(`✔ ${GATE_LABELS[f as GateField]}.`));
    unticked.forEach((f) => details.push(`Centang dibatalkan: ${GATE_LABELS[f as GateField]}.`));
    if (edited.length > 0) {
      details.push(`Diubah: ${edited.map(fieldLabel).join(", ")}.`);
    }
    const invalidated = Array.isArray(payload.invalidated_gates)
      ? (payload.invalidated_gates as unknown[]).filter((f): f is string => typeof f === "string")
      : [];
    if (invalidated.length > 0) {
      details.push(
        `Karena ada perubahan, centang ini harus diperiksa ulang: ${invalidated
          .map(fieldLabel)
          .join(", ")}.`,
      );
    }
  }

  const notes =
    typeof payload.notes === "string" && payload.notes.trim()
      ? payload.notes
      : typeof payload.correction_notes === "string" && payload.correction_notes.trim()
        ? payload.correction_notes
        : null;
  if (notes) {
    details.push(`Catatan: ${notes}`);
  }

  return { sentence, details };
}
