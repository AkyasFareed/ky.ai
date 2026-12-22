import { appConfig } from "@/lib/config";

export interface ApiHealthResponse {
  status: "ok";
  service: string;
  version: string;
  environment: string;
  default_madhhab: string;
  supported_madhhabs: string[];
  timestamp: string;
}

export interface DatabaseHealthResponse {
  status: "ok";
  database: "connected";
  dialect: string;
  pgvector_enabled: boolean | null;
  latency_ms: number;
  timestamp: string;
}

export interface SystemHealthSnapshot {
  api: ApiHealthResponse | null;
  database: DatabaseHealthResponse | null;
  apiReachable: boolean;
  databaseReachable: boolean;
}

async function fetchJson<T>(url: string, signal?: AbortSignal): Promise<T | null> {
  try {
    const response = await fetch(url, {
      method: "GET",
      headers: { Accept: "application/json" },
      cache: "no-store",
      signal,
    });
    if (!response.ok) {
      return null;
    }
    return (await response.json()) as T;
  } catch {
    return null;
  }
}

export async function fetchSystemHealth(
  baseUrl: string = appConfig.apiBaseUrl,
  signal?: AbortSignal,
): Promise<SystemHealthSnapshot> {
  const normalized = baseUrl.replace(/\/+$/, "");
  const [api, database] = await Promise.all([
    fetchJson<ApiHealthResponse>(`${normalized}/health`, signal),
    fetchJson<DatabaseHealthResponse>(`${normalized}/health/db`, signal),
  ]);

  return {
    api,
    database,
    apiReachable: api !== null,
    databaseReachable: database !== null,
  };
}
