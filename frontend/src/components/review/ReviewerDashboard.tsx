"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";

import { useAdminSession } from "@/components/admin/AdminSession";
import { Notice, buttonClass, inputClass, labelClass } from "@/components/admin/ui";
import {
  QUEUE_FILTER_OPTIONS,
  getStagingAuditHistory,
  getStagingRecord,
  listStagingRecords,
  searchShamela,
  stagingStatusLabel,
  type AuditEventItem,
  type StagingRecord,
  type StagingStatus,
} from "@/lib/adminReview";

import { ReviewDetailPanel, statusBadgeClass } from "./ReviewDetailPanel";

function checkCount(record: StagingRecord): number {
  return [
    record.text_transcription_verified,
    record.source_metadata_verified,
    record.translation_verified,
    record.scholarly_attribution_verified,
  ].filter(Boolean).length;
}

function readRecordParam(): string | null {
  if (typeof window === "undefined") return null;
  return new URLSearchParams(window.location.search).get("record");
}

export function ReviewerDashboard() {
  const { auth, apiBaseUrl, handleAuthError } = useAdminSession();

  const [statusFilter, setStatusFilter] = useState<StagingStatus>("pending");
  const [records, setRecords] = useState<StagingRecord[]>([]);
  const [total, setTotal] = useState(0);
  const [loadingQueue, setLoadingQueue] = useState(true);
  const [queueError, setQueueError] = useState<string | null>(null);

  const [selected, setSelected] = useState<StagingRecord | null>(null);
  const [auditEvents, setAuditEvents] = useState<AuditEventItem[]>([]);
  const [loadingAudit, setLoadingAudit] = useState(false);

  const fetchAudit = useCallback(
    async (recordId: string) => {
      setLoadingAudit(true);
      try {
        const res = await getStagingAuditHistory(auth, recordId, apiBaseUrl);
        setAuditEvents(res.items);
      } catch (err) {
        if (handleAuthError(err)) return;
        setAuditEvents([]);
      } finally {
        setLoadingAudit(false);
      }
    },
    [auth, apiBaseUrl, handleAuthError],
  );

  const fetchQueue = useCallback(
    async (status: StagingStatus) => {
      setLoadingQueue(true);
      setQueueError(null);
      try {
        const res = await listStagingRecords(auth, { staging_status: status, limit: 50 }, apiBaseUrl);
        setRecords(res.items);
        setTotal(res.total);
      } catch (err) {
        if (handleAuthError(err)) return;
        setQueueError(err instanceof Error ? err.message : "Gagal memuat daftar.");
      } finally {
        setLoadingQueue(false);
      }
    },
    [auth, apiBaseUrl, handleAuthError],
  );

  useEffect(() => {
    void fetchQueue(statusFilter);
  }, [fetchQueue, statusFilter]);

  // Deep link from the owner dashboard quarantine list: /admin/review?record=<id>
  useEffect(() => {
    const recordId = readRecordParam();
    if (!recordId) return;
    getStagingRecord(auth, recordId, apiBaseUrl)
      .then((record) => {
        setSelected(record);
        void fetchAudit(record.id);
      })
      .catch((err) => {
        handleAuthError(err);
      });
  }, [auth, apiBaseUrl, fetchAudit, handleAuthError]);

  const openRecord = (record: StagingRecord) => {
    setSelected(record);
    setAuditEvents([]);
    void fetchAudit(record.id);
  };

  const handleRecordUpdated = (updated: StagingRecord) => {
    setSelected(updated);
    setRecords((prev) => prev.map((item) => (item.id === updated.id ? updated : item)));
  };

  const closeRecord = () => {
    setSelected(null);
    void fetchQueue(statusFilter);
  };

  if (selected) {
    return (
      <ReviewDetailPanel
        key={selected.id}
        record={selected}
        auditEvents={auditEvents}
        loadingAudit={loadingAudit}
        onRecordUpdated={handleRecordUpdated}
        onRefreshAudit={(id) => void fetchAudit(id)}
        onClose={closeRecord}
      />
    );
  }

  return (
    <div className="space-y-6">
      <section
        aria-labelledby="queue-heading"
        className="space-y-4 rounded-2xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-5"
      >
        <h2 id="queue-heading" className="text-xl font-bold">
          Daftar yang perlu diperiksa
        </h2>
        <div role="group" aria-label="Saring daftar" className="flex flex-wrap gap-2">
          {QUEUE_FILTER_OPTIONS.map((option) => (
            <button
              key={option.id}
              type="button"
              aria-pressed={statusFilter === option.id}
              onClick={() => setStatusFilter(option.id)}
              className={statusFilter === option.id ? buttonClass.primary : buttonClass.secondary}
            >
              {option.label}
            </button>
          ))}
        </div>

        {queueError ? <Notice tone="error">{queueError}</Notice> : null}

        {loadingQueue ? (
          <p className="text-base text-[var(--ink-secondary)]">Memuat daftar...</p>
        ) : records.length === 0 ? (
          <p className="text-base" data-testid="review-queue-empty">
            Tidak ada kutipan di bagian ini.
          </p>
        ) : (
          <>
            <p className="text-base text-[var(--ink-secondary)]">{total} kutipan</p>
            <ul className="space-y-3" data-testid="review-queue-list">
              {records.map((record) => (
                <li key={record.id}>
                  <button
                    type="button"
                    onClick={() => openRecord(record)}
                    data-testid={`queue-item-${record.id}`}
                    className="flex w-full min-h-16 flex-col gap-2 rounded-xl border-2 border-[var(--surface-border)] p-4 text-left hover:border-[var(--accent-primary)] focus-visible:outline-3 focus-visible:outline-[var(--accent-primary)]"
                  >
                    <span className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-lg font-semibold">
                        {record.book_title_latin || record.book_title_arabic || "Kitab tanpa judul"}
                        {record.printed_page_label ? ` · Hal. ${record.printed_page_label}` : ""}
                      </span>
                      <span
                        className={`rounded-full px-3 py-1 text-sm font-semibold ${statusBadgeClass(record.staging_status)}`}
                      >
                        {stagingStatusLabel(record.staging_status)}
                      </span>
                    </span>
                    <span
                      lang="ar"
                      dir="rtl"
                      className="font-arabic line-clamp-2 text-xl leading-loose text-[var(--ink-primary)]"
                    >
                      {record.original_arabic_text}
                    </span>
                    <span className="text-sm text-[var(--ink-secondary)]">
                      {checkCount(record)} dari 4 pemeriksaan selesai
                      {record.author_name ? ` · ${record.author_name}` : ""}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </>
        )}
      </section>

      <ShamelaSearch onStaged={() => void fetchQueue(statusFilter)} />
    </div>
  );
}

function ShamelaSearch({ onStaged }: { onStaged: () => void }) {
  const { auth, apiBaseUrl, handleAuthError } = useAdminSession();
  const [keywords, setKeywords] = useState("");
  const [stage, setStage] = useState(true);
  const [loading, setLoading] = useState(false);
  const [feedback, setFeedback] = useState<{ tone: "success" | "error"; text: string } | null>(null);

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const list = keywords
      .split(",")
      .map((part) => part.trim())
      .filter(Boolean);
    if (list.length === 0) return;
    setLoading(true);
    setFeedback(null);
    try {
      const res = await searchShamela(auth, { keywords: list, stage_results: stage }, apiBaseUrl);
      setFeedback({
        tone: "success",
        text: stage
          ? `Ditemukan ${res.results_count} hasil. ${res.staged_new_count} kutipan baru disimpan untuk diperiksa, ${res.staged_duplicate_count} sudah ada sebelumnya.`
          : `Ditemukan ${res.results_count} hasil (belum disimpan).`,
      });
      if (stage && res.staged_new_count > 0) onStaged();
    } catch (err) {
      if (handleAuthError(err)) return;
      setFeedback({ tone: "error", text: err instanceof Error ? err.message : "Pencarian gagal." });
    } finally {
      setLoading(false);
    }
  };

  return (
    <section
      aria-labelledby="shamela-heading"
      className="space-y-4 rounded-2xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-5"
    >
      <h2 id="shamela-heading" className="text-xl font-bold">
        Cari di Maktabah Syamilah
      </h2>
      <form onSubmit={submit} className="space-y-3">
        <label htmlFor="shamela-keywords-input" className={labelClass}>
          Kata kunci (pisahkan dengan koma)
        </label>
        <input
          id="shamela-keywords-input"
          type="text"
          value={keywords}
          onChange={(event) => setKeywords(event.target.value)}
          placeholder="Contoh: نواقض الوضوء, التيمم"
          className={inputClass}
        />
        <label className="flex min-h-12 items-center gap-3 text-base">
          <input
            type="checkbox"
            checked={stage}
            onChange={(event) => setStage(event.target.checked)}
            className="h-5 w-5"
          />
          Simpan untuk diperiksa
        </label>
        <button type="submit" disabled={loading || !keywords.trim()} className={buttonClass.primary}>
          {loading ? "Mencari..." : "Cari"}
        </button>
      </form>
      {feedback ? <Notice tone={feedback.tone}>{feedback.text}</Notice> : null}
    </section>
  );
}
