import { adminRequest, type AdminAuthCredentials } from "@/lib/adminReview";
import { appConfig } from "@/lib/config";

export type ReviewerRole = "admin" | "curator" | "scholar_reviewer";

export interface ReviewerProfile {
  id: string;
  email: string;
  display_name: string;
  honorific: string | null;
  institution: string | null;
  expertise: string | null;
  role: ReviewerRole;
  is_active: boolean;
  last_login_at: string | null;
}

export interface LoginResponse {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
  reviewer: ReviewerProfile;
}

export interface CurrentActor {
  actor_id: string;
  actor_type: string;
  display_name: string | null;
  roles: string[];
  can_verify_scholarly_attribution: boolean;
  reviewer: ReviewerProfile | null;
}

export interface ReviewerDirectoryEntry {
  id: string;
  actor_id: string;
  display_name: string;
  honorific: string | null;
  institution: string | null;
  role: ReviewerRole;
  is_active: boolean;
}

export interface ReviewerListResponse {
  items: ReviewerProfile[];
  total: number;
}

export interface ReviewerCreatePayload {
  email: string;
  display_name: string;
  honorific?: string | null;
  institution?: string | null;
  expertise?: string | null;
  role: ReviewerRole;
  password: string;
  conflict_of_interest_statement?: string | null;
}

export interface ReviewerUpdatePayload {
  display_name?: string;
  honorific?: string | null;
  institution?: string | null;
  expertise?: string | null;
  role?: ReviewerRole;
  is_active?: boolean;
  password?: string;
  conflict_of_interest_statement?: string | null;
}

export const MIN_PASSWORD_LENGTH = 10;

export const ROLE_OPTIONS: ReadonlyArray<{ id: ReviewerRole; label: string; explanation: string }> =
  [
    {
      id: "curator",
      label: "Kurator",
      explanation:
        "Santri/mahasiswa terlatih. Boleh mencari kitab, mengecek teks Arab, judul, halaman dan terjemahan. Tidak boleh memeriksa isi hukum.",
    },
    {
      id: "scholar_reviewer",
      label: "Reviewer Ilmiah (kyai/ustadz)",
      explanation:
        "Semua tugas kurator, ditambah memeriksa isi hukum & penisbatan pendapat. Tetap tidak boleh menyetujui hasil kerjanya sendiri.",
    },
    {
      id: "admin",
      label: "Admin teknis",
      explanation:
        "Mengurus server, akun reviewer, dan keputusan lisensi. Admin teknis tidak boleh memeriksa isi hukum.",
    },
  ];

export function roleLabel(role: string): string {
  return ROLE_OPTIONS.find((option) => option.id === role)?.label ?? role;
}

/* ----------------------------- API calls ----------------------------- */

export function login(
  email: string,
  password: string,
  baseUrl: string = appConfig.apiBaseUrl,
): Promise<LoginResponse> {
  return adminRequest<LoginResponse>(
    "/api/v1/auth/login",
    null,
    { method: "POST", body: JSON.stringify({ email, password }) },
    baseUrl,
  );
}

export function fetchCurrentActor(
  auth: AdminAuthCredentials,
  baseUrl: string = appConfig.apiBaseUrl,
): Promise<CurrentActor> {
  return adminRequest<CurrentActor>("/api/v1/auth/me", auth, { method: "GET" }, baseUrl);
}

export function fetchReviewerDirectory(
  auth: AdminAuthCredentials,
  baseUrl: string = appConfig.apiBaseUrl,
): Promise<{ items: ReviewerDirectoryEntry[] }> {
  return adminRequest<{ items: ReviewerDirectoryEntry[] }>(
    "/api/v1/admin/reviewers/directory",
    auth,
    { method: "GET" },
    baseUrl,
  );
}

export function listReviewers(
  auth: AdminAuthCredentials,
  baseUrl: string = appConfig.apiBaseUrl,
): Promise<ReviewerListResponse> {
  return adminRequest<ReviewerListResponse>("/api/v1/admin/reviewers", auth, { method: "GET" }, baseUrl);
}

export function createReviewer(
  auth: AdminAuthCredentials,
  payload: ReviewerCreatePayload,
  baseUrl: string = appConfig.apiBaseUrl,
): Promise<ReviewerProfile> {
  return adminRequest<ReviewerProfile>(
    "/api/v1/admin/reviewers",
    auth,
    { method: "POST", body: JSON.stringify(payload) },
    baseUrl,
  );
}

export function updateReviewer(
  auth: AdminAuthCredentials,
  reviewerId: string,
  payload: ReviewerUpdatePayload,
  baseUrl: string = appConfig.apiBaseUrl,
): Promise<ReviewerProfile> {
  return adminRequest<ReviewerProfile>(
    `/api/v1/admin/reviewers/${encodeURIComponent(reviewerId)}`,
    auth,
    { method: "PATCH", body: JSON.stringify(payload) },
    baseUrl,
  );
}

/* --------------------------- Session storage -------------------------- */

const SESSION_STORAGE_KEY = "kyai.admin.session";

export interface StoredSession {
  auth: AdminAuthCredentials;
  /** Epoch ms after which the token is considered expired (bearer sessions only). */
  expiresAt: number | null;
}

function storage(): Storage | null {
  try {
    return typeof window !== "undefined" ? window.sessionStorage : null;
  } catch {
    return null;
  }
}

export function saveSession(session: StoredSession): void {
  storage()?.setItem(SESSION_STORAGE_KEY, JSON.stringify(session));
}

export function loadSession(now: number = Date.now()): StoredSession | null {
  const raw = storage()?.getItem(SESSION_STORAGE_KEY);
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw) as StoredSession;
    if (!parsed?.auth?.token || (parsed.auth.mode !== "bearer" && parsed.auth.mode !== "api_key")) {
      clearSession();
      return null;
    }
    if (parsed.expiresAt !== null && parsed.expiresAt <= now) {
      clearSession();
      return null;
    }
    return parsed;
  } catch {
    clearSession();
    return null;
  }
}

export function clearSession(): void {
  storage()?.removeItem(SESSION_STORAGE_KEY);
}

/**
 * The developer API-key fallback is only offered in local development builds.
 * lib/config.ts has no environment flag, so NODE_ENV is the single switch.
 */
export function isDevModeAvailable(): boolean {
  return process.env.NODE_ENV === "development";
}

/* ----------------------------- Name helpers ---------------------------- */

export function formatReviewerName(entry: {
  honorific?: string | null;
  display_name?: string | null;
}): string {
  const name = (entry.display_name ?? "").trim();
  const honorific = (entry.honorific ?? "").trim();
  return [honorific, name].filter(Boolean).join(" ") || "Reviewer";
}

export function greetingName(actor: CurrentActor | null): string {
  if (!actor) return "";
  if (actor.reviewer) return formatReviewerName(actor.reviewer);
  if (actor.display_name) return actor.display_name;
  if (actor.actor_id === "configured_admin") return "Pengembang";
  return "Reviewer";
}

/** Resolve a `*_verified_by` actor id to a readable name using the reviewer directory. */
export function resolveActorName(
  actorId: string | null | undefined,
  directory: ReadonlyArray<ReviewerDirectoryEntry>,
): string {
  if (!actorId) return "";
  const entry = directory.find((item) => item.actor_id === actorId || item.id === actorId);
  if (entry) return formatReviewerName(entry);
  if (actorId === "configured_admin") return "Admin (mode pengembang)";
  return "reviewer lain";
}
