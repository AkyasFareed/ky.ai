"use client";

import Link from "next/link";
import { useCallback, useState, type FormEvent } from "react";

import {
  fetchAdminMetrics,
  fetchAdminStats,
  triggerEmbeddingSync,
  type AdminMetricsResponse,
  type AdminStatsResponse,
  type EmbeddingSyncResponse,
} from "@/lib/adminOps";
import type { AdminAuthCredentials, AdminAuthMode } from "@/lib/adminReview";
import { fetchSystemHealth, type SystemHealthSnapshot } from "@/lib/api";
import { appConfig } from "@/lib/config";

interface AdminDashboardProps {
  apiBaseUrl?: string;
}

export function AdminDashboard({ apiBaseUrl = appConfig.apiBaseUrl }: AdminDashboardProps) {
  const [authMode, setAuthMode] = useState<AdminAuthMode>("bearer");
  const [credentialInput, setCredentialInput] = useState("");
  const [auth, setAuth] = useState<AdminAuthCredentials | null>(null);
  const [authError, setAuthError] = useState<string | null>(null);
  const [unlocking, setUnlocking] = useState(false);

  const [health, setHealth] = useState<SystemHealthSnapshot | null>(null);
  const [stats, setStats] = useState<AdminStatsResponse | null>(null);
  const [metrics, setMetrics] = useState<AdminMetricsResponse | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [opsError, setOpsError] = useState<string | null>(null);

  const [syncingEmbeddings, setSyncingEmbeddings] = useState(false);
  const [syncResult, setSyncResult] = useState<EmbeddingSyncResponse | null>(null);
  const [syncError, setSyncError] = useState<string | null>(null);

  const loadSnapshot = useCallback(
    async (credentials: AdminAuthCredentials) => {
      setRefreshing(true);
      setOpsError(null);
      try {
        const [healthSnap, statsData, metricsData] = await Promise.all([
          fetchSystemHealth(apiBaseUrl),
          fetchAdminStats(credentials, apiBaseUrl),
          fetchAdminMetrics(credentials, apiBaseUrl),
        ]);
        setHealth(healthSnap);
        setStats(statsData);
        setMetrics(metricsData);
        return true;
      } catch (err) {
        setOpsError(
          err instanceof Error ? err.message : "Failed to load operational telemetry.",
        );
        return false;
      } finally {
        setRefreshing(false);
      }
    },
    [apiBaseUrl],
  );

  async function handleUnlock(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = credentialInput.trim();
    if (!trimmed) return;

    const credentials: AdminAuthCredentials = { mode: authMode, token: trimmed };
    setUnlocking(true);
    setAuthError(null);

    try {
      const [healthSnap, statsData, metricsData] = await Promise.all([
        fetchSystemHealth(apiBaseUrl),
        fetchAdminStats(credentials, apiBaseUrl),
        fetchAdminMetrics(credentials, apiBaseUrl),
      ]);
      setAuth(credentials);
      setCredentialInput("");
      setHealth(healthSnap);
      setStats(statsData);
      setMetrics(metricsData);
    } catch (err) {
      setAuthError(
        err instanceof Error
          ? err.message
          : "Authentication failed. Check your Bearer JWT token or Admin API Key.",
      );
    } finally {
      setUnlocking(false);
    }
  }

  function handleLockSession() {
    setAuth(null);
    setHealth(null);
    setStats(null);
    setMetrics(null);
    setSyncResult(null);
    setSyncError(null);
    setOpsError(null);
  }

  async function handleSyncEmbeddings() {
    if (!auth) return;
    setSyncingEmbeddings(true);
    setSyncError(null);
    setSyncResult(null);
    try {
      const result = await triggerEmbeddingSync(auth, { force: false, limit: 50 }, apiBaseUrl);
      setSyncResult(result);
      void loadSnapshot(auth);
    } catch (err) {
      setSyncError(
        err instanceof Error ? err.message : "Embedding sync failed.",
      );
    } finally {
      setSyncingEmbeddings(false);
    }
  }

  if (!auth) {
    return (
      <section
        data-testid="admin-ops-auth-gate"
        className="mx-auto max-w-lg rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-6 shadow-xs"
      >
        <h2 className="text-base font-semibold text-[var(--ink-primary)]">
          Admin Operations Authentication
        </h2>
        <p className="mt-1 text-xs leading-relaxed text-[var(--ink-secondary)]">
          Authenticate with an Admin Bearer JWT token (production RBAC) or dev Admin API Key to
          view live database counts, operational metrics, and trigger embedding synchronization.
          Credentials remain strictly in memory.
        </p>

        <form onSubmit={handleUnlock} className="mt-4 space-y-4">
          <div>
            <label
              htmlFor="ops-auth-mode-select"
              className="block text-xs font-medium text-[var(--ink-secondary)]"
            >
              Authentication Mode
            </label>
            <select
              id="ops-auth-mode-select"
              value={authMode}
              onChange={(e) => {
                setAuthMode(e.target.value as AdminAuthMode);
                setAuthError(null);
              }}
              className="mt-1.5 w-full rounded-lg border border-[var(--surface-border)] bg-[var(--surface-bg)] px-3 py-2 text-sm font-medium text-[var(--ink-primary)]"
            >
              <option value="bearer">Bearer JWT Token (Production)</option>
              <option value="api_key">Admin API Key (Dev Fallback)</option>
            </select>
          </div>

          <div>
            <label
              htmlFor="ops-credential-input"
              className="block text-xs font-medium text-[var(--ink-secondary)]"
            >
              {authMode === "bearer" ? "Bearer JWT Token" : "Admin API Key"}
            </label>
            <input
              id="ops-credential-input"
              type="password"
              autoComplete="off"
              value={credentialInput}
              onChange={(e) => setCredentialInput(e.target.value)}
              placeholder={
                authMode === "bearer" ? "Paste Bearer JWT token" : "Enter X-Admin-API-Key"
              }
              className="mt-1.5 w-full rounded-lg border border-[var(--surface-border)] bg-[var(--surface-paper)] px-3.5 py-2.5 text-sm text-[var(--ink-primary)] focus:border-[var(--accent-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-primary)]/20"
            />
          </div>

          {authError && (
            <p role="alert" className="text-xs font-medium text-red-700">
              {authError}
            </p>
          )}

          <button
            type="submit"
            disabled={unlocking || credentialInput.trim().length === 0}
            className="w-full rounded-lg bg-[var(--accent-primary)] px-4 py-2.5 text-sm font-semibold text-white transition-opacity hover:opacity-90 disabled:opacity-50"
          >
            {unlocking ? "Verifying Session..." : "Open Admin Operations"}
          </button>
        </form>
      </section>
    );
  }

  return (
    <div data-testid="admin-ops-dashboard" className="space-y-6">
      {/* Actions Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-4">
        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            disabled={syncingEmbeddings}
            onClick={() => void handleSyncEmbeddings()}
            className="rounded-lg bg-[var(--accent-primary)] px-4 py-2 text-xs font-semibold text-white transition-opacity hover:opacity-90 disabled:opacity-50"
          >
            {syncingEmbeddings ? "Syncing Embeddings..." : "Sync Embeddings"}
          </button>
          <button
            type="button"
            disabled={refreshing}
            onClick={() => void loadSnapshot(auth)}
            className="rounded-lg border border-[var(--surface-border)] bg-[var(--surface-bg)] px-3.5 py-2 text-xs font-medium text-[var(--ink-primary)] hover:bg-[var(--surface-subtle)] disabled:opacity-50"
          >
            {refreshing ? "Refreshing..." : "Refresh"}
          </button>
          <Link
            href="/admin/review"
            className="rounded-lg border border-[var(--accent-primary)]/40 bg-[var(--accent-subtle)] px-3.5 py-2 text-xs font-semibold text-[var(--accent-primary)] transition-colors hover:bg-[var(--accent-primary)] hover:text-white"
          >
            Open Reviewer Queue &rarr;
          </Link>
        </div>

        <button
          type="button"
          onClick={handleLockSession}
          className="rounded-lg border border-[var(--surface-border)] bg-[var(--surface-bg)] px-3 py-2 text-xs font-medium text-[var(--ink-secondary)] hover:text-[var(--ink-primary)]"
        >
          Lock Session
        </button>
      </div>

      {opsError && (
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-4 text-xs text-red-900">
          {opsError}
        </div>
      )}

      {syncError && (
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-4 text-xs text-red-900">
          Embedding sync error: {syncError}
        </div>
      )}

      {syncResult && (
        <div
          role="status"
          data-testid="embedding-sync-banner"
          className="rounded-lg border border-[var(--accent-primary)]/30 bg-[var(--accent-subtle)] px-4 py-3 text-xs text-[var(--accent-primary)]"
        >
          <span className="font-semibold">Embedding Sync Complete</span> ({syncResult.model_name} ·{" "}
          {syncResult.dimensions}d):{" "}
          <strong>{syncResult.updated_count}</strong> updated,{" "}
          <strong>{syncResult.skipped_count}</strong> skipped,{" "}
          <strong>{syncResult.failed_count}</strong> failed.
        </div>
      )}

      {/* System Health */}
      <section aria-label="System and database health" className="grid gap-4 sm:grid-cols-2">
        <div className="rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-4">
          <p className="text-xs font-semibold uppercase tracking-wider text-[var(--ink-secondary)]">
            Backend API Health
          </p>
          <p className="mt-2 text-sm font-semibold text-[var(--ink-primary)]">
            {health?.apiReachable
              ? `Healthy (v${health.api?.version ?? "0.1.0"} · ${health.api?.environment ?? "unknown"})`
              : "Unavailable"}
          </p>
        </div>

        <div className="rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-4">
          <p className="text-xs font-semibold uppercase tracking-wider text-[var(--ink-secondary)]">
            PostgreSQL + pgvector
          </p>
          <p className="mt-2 text-sm font-semibold text-[var(--ink-primary)]">
            {health?.databaseReachable
              ? `Connected (${health.database?.latency_ms ?? 0} ms${
                  health.database?.pgvector_enabled ? " · pgvector active" : ""
                })`
              : "Unavailable"}
          </p>
        </div>
      </section>

      {/* Corpus & Staging DB Stats */}
      {stats && (
        <section
          aria-label="Database corpus statistics"
          data-testid="admin-stats-section"
          className="space-y-4 rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-5"
        >
          <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-primary)]">
            Knowledge Base &amp; Staging Counts
          </h2>

          <dl className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
            <div className="rounded-lg border border-[var(--surface-border)] bg-[var(--surface-bg)] p-3">
              <dt className="text-[11px] text-[var(--ink-secondary)]">Sources</dt>
              <dd className="mt-1 text-lg font-bold text-[var(--ink-primary)]">
                {stats.sources_public_eligible} / {stats.sources_total}
              </dd>
              <p className="text-[10px] text-[var(--ink-secondary)]">Public / Total</p>
            </div>
            <div className="rounded-lg border border-[var(--surface-border)] bg-[var(--surface-bg)] p-3">
              <dt className="text-[11px] text-[var(--ink-secondary)]">Books</dt>
              <dd className="mt-1 text-lg font-bold text-[var(--ink-primary)]">
                {stats.books_total}
              </dd>
            </div>
            <div className="rounded-lg border border-[var(--surface-border)] bg-[var(--surface-bg)] p-3">
              <dt className="text-[11px] text-[var(--ink-secondary)]">Passages</dt>
              <dd className="mt-1 text-lg font-bold text-[var(--ink-primary)]">
                {stats.passages_public_eligible} / {stats.passages_total}
              </dd>
              <p className="text-[10px] text-[var(--ink-secondary)]">Public / Total</p>
            </div>
            <div className="rounded-lg border border-[var(--surface-border)] bg-[var(--surface-bg)] p-3">
              <dt className="text-[11px] text-[var(--ink-secondary)]">Embeddings</dt>
              <dd className="mt-1 text-lg font-bold text-[var(--ink-primary)]">
                {stats.embeddings_total}
              </dd>
            </div>
            <div className="rounded-lg border border-[var(--surface-border)] bg-[var(--surface-bg)] p-3">
              <dt className="text-[11px] text-[var(--ink-secondary)]">Audit Events</dt>
              <dd className="mt-1 text-lg font-bold text-[var(--ink-primary)]">
                {stats.audit_events_total}
              </dd>
            </div>
            <div className="rounded-lg border border-[var(--surface-border)] bg-[var(--surface-bg)] p-3">
              <dt className="text-[11px] text-[var(--ink-secondary)]">Pending Review</dt>
              <dd className="mt-1 text-lg font-bold text-amber-800">
                {stats.staging_by_status.pending + stats.staging_by_status.correction_requested}
              </dd>
            </div>
          </dl>

          <div className="border-t border-[var(--surface-border)] pt-3">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-secondary)]">
              Staging Queue Breakdown
            </p>
            <div className="mt-2 flex flex-wrap gap-2 text-xs">
              {(
                [
                  ["Pending", stats.staging_by_status.pending],
                  ["Processing", stats.staging_by_status.processing],
                  ["Correction Requested", stats.staging_by_status.correction_requested],
                  ["Approved", stats.staging_by_status.approved],
                  ["Rejected", stats.staging_by_status.rejected],
                ] as const
              ).map(([label, count]) => (
                <span
                  key={label}
                  className="rounded-full border border-[var(--surface-border)] bg-[var(--surface-paper)] px-3 py-1"
                >
                  {label}: <strong>{count}</strong>
                </span>
              ))}
            </div>
          </div>
        </section>
      )}

      {/* Operational Metrics */}
      {metrics && (
        <section
          aria-label="API operational metrics"
          data-testid="admin-metrics-section"
          className="space-y-4 rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-5"
        >
          <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-primary)]">
            Runtime API Metrics
          </h2>

          <dl className="grid gap-3 sm:grid-cols-4 lg:grid-cols-7">
            {[
              ["Total Requests", String(metrics.requests_total)],
              ["4xx Errors", String(metrics.errors_4xx)],
              ["5xx Errors", String(metrics.errors_5xx)],
              ["Auth Failures", String(metrics.auth_failures)],
              ["Rate Limited", String(metrics.rate_limited_total)],
              ["Timeouts", String(metrics.timeouts_total)],
              ["Avg Latency", `${metrics.avg_latency_ms} ms`],
            ].map(([label, value]) => (
              <div
                key={label}
                className="rounded-lg border border-[var(--surface-border)] bg-[var(--surface-bg)] p-3"
              >
                <dt className="text-[11px] text-[var(--ink-secondary)]">{label}</dt>
                <dd className="mt-1 font-mono text-base font-bold text-[var(--ink-primary)]">
                  {value}
                </dd>
              </div>
            ))}
          </dl>

          <div className="border-t border-[var(--surface-border)] pt-3">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-secondary)]">
              Domain Latencies
            </p>
            <div className="mt-2 grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
              {Object.entries(metrics.domains).map(([domain, data]) => (
                <div
                  key={domain}
                  className="flex items-center justify-between rounded-lg border border-[var(--surface-border)] bg-[var(--surface-paper)] px-3 py-2 text-xs"
                >
                  <span className="capitalize font-medium text-[var(--ink-primary)]">{domain}</span>
                  <span className="font-mono text-[var(--ink-secondary)]">
                    {data.count} req · {data.avg_latency_ms} ms
                  </span>
                </div>
              ))}
            </div>
          </div>
        </section>
      )}
    </div>
  );
}
