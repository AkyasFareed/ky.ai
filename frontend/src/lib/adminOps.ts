import { AdminApiError, type AdminAuthCredentials } from "@/lib/adminReview";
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

function authHeader(auth: AdminAuthCredentials): Record<string, string> {
  if (auth.mode === "bearer") {
    return { Authorization: `Bearer ${auth.token}` };
  }
  return { "X-Admin-API-Key": auth.token };
}

async function opsFetch<T>(
  path: string,
  auth: AdminAuthCredentials,
  options: RequestInit = {},
  baseUrl: string = appConfig.apiBaseUrl,
): Promise<T> {
  const normalizedBase = baseUrl.replace(/\/+$/, "");
  const headers: Record<string, string> = {
    Accept: "application/json",
    ...authHeader(auth),
  };
  if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
  }

  const response = await fetch(`${normalizedBase}${path}`, {
    ...options,
    headers,
    cache: "no-store",
  });

  if (!response.ok) {
    let detail = `Admin Ops request failed with status ${response.status}.`;
    try {
      const payload = (await response.json()) as { detail?: string; message?: string };
      if (typeof payload.detail === "string" && payload.detail.trim()) {
        detail = payload.detail;
      } else if (typeof payload.message === "string" && payload.message.trim()) {
        detail = payload.message;
      }
    } catch {
      // Keep default status message.
    }
    throw new AdminApiError(detail, response.status);
  }

  return (await response.json()) as T;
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
