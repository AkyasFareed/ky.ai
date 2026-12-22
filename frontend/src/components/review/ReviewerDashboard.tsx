"use client";

import { useCallback, useState, type FormEvent } from "react";

import { ReviewDetailPanel } from "@/components/review/ReviewDetailPanel";
import {
  LICENSE_STATUS_OPTIONS,
  SOURCE_TYPE_OPTIONS,
  STAGING_STATUS_OPTIONS,
  getStagingAuditHistory,
  listStagingRecords,
  searchShamela,
  type AdminAuthCredentials,
  type AdminAuthMode,
  type AuditEventItem,
  type LicenseStatus,
  type SourceType,
  type StagingRecord,
  type StagingStatus,
} from "@/lib/adminReview";
import { appConfig } from "@/lib/config";

interface ReviewerDashboardProps {
  apiBaseUrl?: string;
}

export function ReviewerDashboard({ apiBaseUrl = appConfig.apiBaseUrl }: ReviewerDashboardProps) {
  const [authMode, setAuthMode] = useState<AdminAuthMode>("bearer");
  const [credentialInput, setCredentialInput] = useState("");
  const [auth, setAuth] = useState<AdminAuthCredentials | null>(null);
  const [authError, setAuthError] = useState<string | null>(null);
  const [unlocking, setUnlocking] = useState(false);

  const [records, setRecords] = useState<StagingRecord[]>([]);
  const [totalRecords, setTotalRecords] = useState(0);
  const [loadingQueue, setLoadingQueue] = useState(false);
  const [queueError, setQueueError] = useState<string | null>(null);

  const [statusFilter, setStatusFilter] = useState<StagingStatus | "">("");
  const [licenseFilter, setLicenseFilter] = useState<LicenseStatus | "">("");
  const [sourceTypeFilter, setSourceTypeFilter] = useState<SourceType | "">("");

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [auditEvents, setAuditEvents] = useState<AuditEventItem[]>([]);
  const [loadingAudit, setLoadingAudit] = useState(false);

  // Shamela MCP search & stage state
  const [shamelaKeywords, setShamelaKeywords] = useState("");
  const [stageShamelaResults, setStageShamelaResults] = useState(true);
  const [shamelaLoading, setShamelaLoading] = useState(false);
  const [shamelaFeedback, setShamelaFeedback] = useState<string | null>(null);

  const fetchAudit = useCallback(
    async (credentials: AdminAuthCredentials, recordId: string) => {
      setLoadingAudit(true);
      try {
        const res = await getStagingAuditHistory(credentials, recordId, apiBaseUrl);
        setAuditEvents(res.items);
      } catch {
        setAuditEvents([]);
      } finally {
        setLoadingAudit(false);
      }
    },
    [apiBaseUrl],
  );

  const fetchQueue = useCallback(
    async (
      credentials: AdminAuthCredentials,
      filters: {
        staging_status: StagingStatus | "";
        license_status: LicenseStatus | "";
        source_type: SourceType | "";
      },
    ) => {
      setLoadingQueue(true);
      setQueueError(null);
      try {
        const res = await listStagingRecords(credentials, filters, apiBaseUrl);
        setRecords(res.items);
        setTotalRecords(res.total);
        if (res.items.length > 0) {
          const nextSelected = res.items.find((item) => item.id === selectedId) ?? res.items[0];
          setSelectedId(nextSelected.id);
          void fetchAudit(credentials, nextSelected.id);
        } else {
          setSelectedId(null);
          setAuditEvents([]);
        }
        return true;
      } catch (err) {
        setQueueError(err instanceof Error ? err.message : "Failed to load staging queue.");
        return false;
      } finally {
        setLoadingQueue(false);
      }
    },
    [apiBaseUrl, fetchAudit, selectedId],
  );

  async function handleUnlock(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = credentialInput.trim();
    if (!trimmed) return;

    const credentials: AdminAuthCredentials = { mode: authMode, token: trimmed };

    setUnlocking(true);
    setAuthError(null);
    try {
      const res = await listStagingRecords(
        credentials,
        {
          staging_status: statusFilter,
          license_status: licenseFilter,
          source_type: sourceTypeFilter,
        },
        apiBaseUrl,
      );
      setAuth(credentials);
      setCredentialInput("");
      setRecords(res.items);
      setTotalRecords(res.total);
      if (res.items.length > 0) {
        setSelectedId(res.items[0].id);
        void fetchAudit(credentials, res.items[0].id);
      }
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
    setRecords([]);
    setTotalRecords(0);
    setSelectedId(null);
    setAuditEvents([]);
    setShamelaFeedback(null);
  }

  function handleFilterChange(next: {
    staging_status?: StagingStatus | "";
    license_status?: LicenseStatus | "";
    source_type?: SourceType | "";
  }) {
    const updated = {
      staging_status: next.staging_status ?? statusFilter,
      license_status: next.license_status ?? licenseFilter,
      source_type: next.source_type ?? sourceTypeFilter,
    };
    setStatusFilter(updated.staging_status);
    setLicenseFilter(updated.license_status);
    setSourceTypeFilter(updated.source_type);
    if (auth) {
      void fetchQueue(auth, updated);
    }
  }

  function handleSelectRecord(recordId: string) {
    setSelectedId(recordId);
    if (auth) {
      void fetchAudit(auth, recordId);
    }
  }

  function handleRecordUpdated(updated: StagingRecord) {
    setRecords((prev) => prev.map((item) => (item.id === updated.id ? updated : item)));
  }

  async function handleShamelaSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!auth) return;
    const keywords = shamelaKeywords
      .split(",")
      .map((part) => part.trim())
      .filter(Boolean);
    if (keywords.length === 0) return;

    setShamelaLoading(true);
    setShamelaFeedback(null);
    try {
      const res = await searchShamela(
        auth,
        {
          keywords,
          stage_results: stageShamelaResults,
        },
        apiBaseUrl,
      );
      setShamelaFeedback(
        `Shamela MCP (${res.discovered_tool}): ${res.results_count} results, ${res.staged_new_count} newly staged, ${res.staged_duplicate_count} duplicates.`,
      );
      if (stageShamelaResults && res.staged_new_count > 0) {
        void fetchQueue(auth, {
          staging_status: statusFilter,
          license_status: licenseFilter,
          source_type: sourceTypeFilter,
        });
      }
    } catch (err) {
      setShamelaFeedback(
        err instanceof Error ? err.message : "Shamela MCP search failed.",
      );
    } finally {
      setShamelaLoading(false);
    }
  }

  // Session Authentication Gate (Bearer JWT or Dev Fallback Admin API Key)
  if (!auth) {
    return (
      <section
        data-testid="admin-key-gate"
        className="mx-auto max-w-lg rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-6 shadow-xs"
      >
        <h2 className="text-base font-semibold text-[var(--ink-primary)]">
          Reviewer Session Authentication
        </h2>
        <p className="mt-1 text-xs leading-relaxed text-[var(--ink-secondary)]">
          Authenticate with your Bearer JWT token (production RBAC) or development Admin API Key to
          access the ingestion staging queue, verification gates, and controlled import workflow.
          Credentials are kept only in memory for this session.
        </p>

        <form onSubmit={handleUnlock} className="mt-4 space-y-4">
          <div>
            <label
              htmlFor="admin-auth-mode-select"
              className="block text-xs font-medium text-[var(--ink-secondary)]"
            >
              Authentication Mode
            </label>
            <select
              id="admin-auth-mode-select"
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
              htmlFor="admin-credential-input"
              className="block text-xs font-medium text-[var(--ink-secondary)]"
            >
              {authMode === "bearer" ? "Bearer JWT Token" : "Admin API Key"}
            </label>
            <input
              id="admin-credential-input"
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
            {unlocking ? "Verifying Session..." : "Unlock Reviewer Queue"}
          </button>
        </form>
      </section>
    );
  }

  const selectedRecord = records.find((item) => item.id === selectedId) ?? null;

  return (
    <div className="space-y-6">
      {/* Top Bar: Session & Shamela MCP Search */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-4">
        <form onSubmit={handleShamelaSearch} className="flex flex-1 flex-wrap items-center gap-3">
          <label htmlFor="shamela-keywords-input" className="sr-only">
            Shamela MCP Keywords
          </label>
          <input
            id="shamela-keywords-input"
            type="text"
            value={shamelaKeywords}
            onChange={(e) => setShamelaKeywords(e.target.value)}
            placeholder="Shamela MCP keywords (comma-separated)..."
            className="min-w-[220px] flex-1 rounded-lg border border-[var(--surface-border)] bg-[var(--surface-paper)] px-3 py-2 text-xs text-[var(--ink-primary)]"
          />
          <label className="flex items-center gap-1.5 text-xs text-[var(--ink-secondary)]">
            <input
              type="checkbox"
              checked={stageShamelaResults}
              onChange={(e) => setStageShamelaResults(e.target.checked)}
            />
            <span>Stage results</span>
          </label>
          <button
            type="submit"
            disabled={shamelaLoading || shamelaKeywords.trim().length === 0}
            className="rounded-lg border border-[var(--accent-primary)] bg-[var(--accent-subtle)] px-3.5 py-2 text-xs font-semibold text-[var(--accent-primary)] transition-colors hover:bg-[var(--accent-primary)] hover:text-white disabled:opacity-50"
          >
            {shamelaLoading ? "Searching..." : "Search Shamela MCP"}
          </button>
        </form>

        <button
          type="button"
          onClick={handleLockSession}
          className="rounded-lg border border-[var(--surface-border)] bg-[var(--surface-bg)] px-3 py-2 text-xs font-medium text-[var(--ink-secondary)] hover:text-[var(--ink-primary)]"
        >
          Lock Session
        </button>
      </div>

      {shamelaFeedback && (
        <div
          role="status"
          className="rounded-lg border border-[var(--surface-border)] bg-[var(--surface-paper)] px-4 py-2.5 text-xs text-[var(--ink-primary)]"
        >
          {shamelaFeedback}
        </div>
      )}

      {/* Queue Filters */}
      <div className="grid gap-3 rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-4 sm:grid-cols-3">
        <div>
          <label
            htmlFor="filter-staging-status"
            className="block text-xs font-medium text-[var(--ink-secondary)]"
          >
            Staging Status
          </label>
          <select
            id="filter-staging-status"
            value={statusFilter}
            onChange={(e) =>
              handleFilterChange({ staging_status: e.target.value as StagingStatus | "" })
            }
            className="mt-1 w-full rounded-lg border border-[var(--surface-border)] bg-[var(--surface-bg)] px-3 py-2 text-xs text-[var(--ink-primary)]"
          >
            <option value="">All Statuses</option>
            {STAGING_STATUS_OPTIONS.map((opt) => (
              <option key={opt.id} value={opt.id}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label
            htmlFor="filter-license-status"
            className="block text-xs font-medium text-[var(--ink-secondary)]"
          >
            License Status
          </label>
          <select
            id="filter-license-status"
            value={licenseFilter}
            onChange={(e) =>
              handleFilterChange({ license_status: e.target.value as LicenseStatus | "" })
            }
            className="mt-1 w-full rounded-lg border border-[var(--surface-border)] bg-[var(--surface-bg)] px-3 py-2 text-xs text-[var(--ink-primary)]"
          >
            <option value="">All Licenses</option>
            {LICENSE_STATUS_OPTIONS.map((opt) => (
              <option key={opt.id} value={opt.id}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label
            htmlFor="filter-source-type"
            className="block text-xs font-medium text-[var(--ink-secondary)]"
          >
            Source Type
          </label>
          <select
            id="filter-source-type"
            value={sourceTypeFilter}
            onChange={(e) =>
              handleFilterChange({ source_type: e.target.value as SourceType | "" })
            }
            className="mt-1 w-full rounded-lg border border-[var(--surface-border)] bg-[var(--surface-bg)] px-3 py-2 text-xs text-[var(--ink-primary)]"
          >
            <option value="">All Source Types</option>
            {SOURCE_TYPE_OPTIONS.map((opt) => (
              <option key={opt.id} value={opt.id}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>
      </div>

      {queueError && (
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-4 text-xs text-red-900">
          {queueError}
        </div>
      )}

      {/* Master-Detail Workspace */}
      <div className="grid gap-6 lg:grid-cols-[340px_1fr]">
        {/* Queue List */}
        <section
          aria-label="Staging review queue"
          className="space-y-3 rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-4"
        >
          <div className="flex items-center justify-between">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-primary)]">
              Review Queue ({totalRecords})
            </h2>
            {loadingQueue && (
              <span className="text-[11px] text-[var(--ink-secondary)]">Refreshing&hellip;</span>
            )}
          </div>

          {records.length === 0 ? (
            <p className="py-6 text-center text-xs text-[var(--ink-secondary)]">
              No staging records match the active filters.
            </p>
          ) : (
            <ul data-testid="review-queue-list" className="space-y-2">
              {records.map((item) => {
                const isSelected = item.id === selectedId;
                return (
                  <li key={item.id}>
                    <button
                      type="button"
                      onClick={() => handleSelectRecord(item.id)}
                      className={`w-full rounded-lg border p-3 text-left transition-colors ${
                        isSelected
                          ? "border-[var(--accent-primary)] bg-[var(--accent-subtle)]/60"
                          : "border-[var(--surface-border)] bg-[var(--surface-bg)] hover:bg-[var(--surface-paper)]"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2 text-[11px]">
                        <span className="font-semibold text-[var(--ink-primary)]">
                          {item.staging_status.replace(/_/g, " ")}
                        </span>
                        <span className="text-[var(--ink-secondary)]">
                          License: {item.license_status}
                        </span>
                      </div>
                      <p className="mt-1 truncate text-xs font-medium text-[var(--ink-primary)]">
                        {item.book_title_latin || item.book_title_arabic || item.id}
                      </p>
                      <p
                        dir="rtl"
                        lang="ar"
                        className="font-arabic mt-1 line-clamp-1 text-right text-sm text-[var(--ink-secondary)]"
                      >
                        {item.original_arabic_text}
                      </p>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </section>

        {/* Detail Panel */}
        <div>
          {selectedRecord ? (
            <ReviewDetailPanel
              record={selectedRecord}
              auditEvents={auditEvents}
              loadingAudit={loadingAudit}
              auth={auth}
              apiBaseUrl={apiBaseUrl}
              onRecordUpdated={handleRecordUpdated}
              onRefreshAudit={(id) => void fetchAudit(auth, id)}
            />
          ) : (
            <div className="rounded-xl border border-dashed border-[var(--surface-border)] bg-[var(--surface-paper)] p-8 text-center text-sm text-[var(--ink-secondary)]">
              Select a staging record from the queue to inspect verification gates, decisions, and
              audit history.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
