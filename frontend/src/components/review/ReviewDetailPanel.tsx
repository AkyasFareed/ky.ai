"use client";

import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";

import {
  ADMIN_MADHHAB_OPTIONS,
  LICENSE_STATUS_OPTIONS,
  decideStagingRecord,
  importStagingRecord,
  updateStagingValidation,
  type AdminAuthCredentials,
  type AdminMadhhab,
  type AuditEventItem,
  type LicenseStatus,
  type StagingDecision,
  type StagingRecord,
} from "@/lib/adminReview";

interface ReviewDetailPanelProps {
  record: StagingRecord;
  auditEvents: AuditEventItem[];
  loadingAudit: boolean;
  auth: AdminAuthCredentials;
  apiBaseUrl?: string;
  onRecordUpdated: (updated: StagingRecord) => void;
  onRefreshAudit: (recordId: string) => void;
}

function statusBadgeClass(status: string): string {
  switch (status) {
    case "approved":
      return "bg-[var(--accent-subtle)] text-[var(--accent-primary)]";
    case "rejected":
      return "bg-red-100 text-red-800";
    case "correction_requested":
      return "bg-amber-100 text-amber-900";
    default:
      return "bg-[var(--surface-subtle)] text-[var(--ink-secondary)]";
  }
}

export function ReviewDetailPanel({
  record,
  auditEvents,
  loadingAudit,
  auth,
  apiBaseUrl,
  onRecordUpdated,
  onRefreshAudit,
}: ReviewDetailPanelProps) {
  const [sourceMetadataVerified, setSourceMetadataVerified] = useState(
    record.source_metadata_verified,
  );
  const [textTranscriptionVerified, setTextTranscriptionVerified] = useState(
    record.text_transcription_verified,
  );
  const [translationVerified, setTranslationVerified] = useState(record.translation_verified);
  const [scholarlyAttributionVerified, setScholarlyAttributionVerified] = useState(
    record.scholarly_attribution_verified,
  );
  const [licenseStatus, setLicenseStatus] = useState<LicenseStatus>(record.license_status);
  const [licenseEvidence, setLicenseEvidence] = useState(record.license_evidence ?? "");

  const [indonesianTranslation, setIndonesianTranslation] = useState(
    record.indonesian_translation ?? "",
  );
  const [bookTitleLatin, setBookTitleLatin] = useState(record.book_title_latin ?? "");
  const [bookTitleArabic, setBookTitleArabic] = useState(record.book_title_arabic ?? "");
  const [authorName, setAuthorName] = useState(record.author_name ?? "");
  const [editionIdentifier, setEditionIdentifier] = useState(record.edition_identifier ?? "");
  const [publisher, setPublisher] = useState(record.publisher ?? "");
  const [volumeNumber, setVolumeNumber] = useState(
    record.volume_number !== null ? String(record.volume_number) : "",
  );
  const [printedPageLabel, setPrintedPageLabel] = useState(record.printed_page_label ?? "");
  const [madhhab, setMadhhab] = useState<AdminMadhhab | "">(record.madhhab ?? "");

  const [decisionNotes, setDecisionNotes] = useState("");
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{ type: "success" | "error"; text: string } | null>(
    null,
  );

  useEffect(() => {
    setSourceMetadataVerified(record.source_metadata_verified);
    setTextTranscriptionVerified(record.text_transcription_verified);
    setTranslationVerified(record.translation_verified);
    setScholarlyAttributionVerified(record.scholarly_attribution_verified);
    setLicenseStatus(record.license_status);
    setLicenseEvidence(record.license_evidence ?? "");
    setIndonesianTranslation(record.indonesian_translation ?? "");
    setBookTitleLatin(record.book_title_latin ?? "");
    setBookTitleArabic(record.book_title_arabic ?? "");
    setAuthorName(record.author_name ?? "");
    setEditionIdentifier(record.edition_identifier ?? "");
    setPublisher(record.publisher ?? "");
    setVolumeNumber(record.volume_number !== null ? String(record.volume_number) : "");
    setPrintedPageLabel(record.printed_page_label ?? "");
    setMadhhab(record.madhhab ?? "");
    setDecisionNotes("");
    setFeedback(null);
  }, [record]);

  async function handleSaveValidation(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusyAction("validation");
    setFeedback(null);
    try {
      const parsedVolume = volumeNumber.trim() ? Number.parseInt(volumeNumber.trim(), 10) : null;
      const updated = await updateStagingValidation(
        auth,
        record.id,
        {
          source_metadata_verified: sourceMetadataVerified,
          text_transcription_verified: textTranscriptionVerified,
          translation_verified: translationVerified,
          scholarly_attribution_verified: scholarlyAttributionVerified,
          license_status: licenseStatus,
          license_evidence: licenseEvidence.trim() || null,
          indonesian_translation: indonesianTranslation.trim() || null,
          book_title_latin: bookTitleLatin.trim() || null,
          book_title_arabic: bookTitleArabic.trim() || null,
          author_name: authorName.trim() || null,
          edition_identifier: editionIdentifier.trim() || null,
          publisher: publisher.trim() || null,
          volume_number: Number.isNaN(parsedVolume) ? null : parsedVolume,
          printed_page_label: printedPageLabel.trim() || null,
          madhhab: madhhab || null,
        },
        apiBaseUrl,
      );
      onRecordUpdated(updated);
      onRefreshAudit(updated.id);
      setFeedback({ type: "success", text: "Validation gates and metadata saved." });
    } catch (err) {
      setFeedback({
        type: "error",
        text: err instanceof Error ? err.message : "Failed to save validation updates.",
      });
    } finally {
      setBusyAction(null);
    }
  }

  async function handleDecision(decision: StagingDecision) {
    setBusyAction(decision);
    setFeedback(null);
    try {
      const updated = await decideStagingRecord(
        auth,
        record.id,
        {
          decision,
          notes: decisionNotes.trim() || undefined,
        },
        apiBaseUrl,
      );
      onRecordUpdated(updated);
      onRefreshAudit(updated.id);
      setDecisionNotes("");
      setFeedback({
        type: "success",
        text: `Decision recorded: ${decision.replace(/_/g, " ")}.`,
      });
    } catch (err) {
      setFeedback({
        type: "error",
        text: err instanceof Error ? err.message : "Failed to submit reviewer decision.",
      });
    } finally {
      setBusyAction(null);
    }
  }

  async function handleImport() {
    setBusyAction("import");
    setFeedback(null);
    try {
      const result = await importStagingRecord(auth, record.id, apiBaseUrl);
      const updated: StagingRecord = {
        ...record,
        imported_passage_id: result.passage_id,
        imported_at: new Date().toISOString(),
      };
      onRecordUpdated(updated);
      onRefreshAudit(record.id);
      setFeedback({
        type: "success",
        text: `Imported into public knowledge base (Passage ${result.passage_id}).`,
      });
    } catch (err) {
      setFeedback({
        type: "error",
        text: err instanceof Error ? err.message : "Controlled import failed.",
      });
    } finally {
      setBusyAction(null);
    }
  }

  const isImported = Boolean(record.imported_passage_id);

  return (
    <div
      data-testid="review-detail-panel"
      className="space-y-6 rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-5 shadow-xs"
    >
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[var(--surface-border)] pb-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span
              data-testid="detail-staging-status"
              className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${statusBadgeClass(record.staging_status)}`}
            >
              {record.staging_status.replace(/_/g, " ")}
            </span>
            <span className="rounded-full bg-[var(--surface-subtle)] px-2.5 py-0.5 text-xs text-[var(--ink-secondary)]">
              {record.source_type.replace(/_/g, " ")}
            </span>
            <span className="text-xs text-[var(--ink-secondary)]">Provider: {record.provider}</span>
          </div>
          <h2 className="mt-2 text-lg font-semibold text-[var(--ink-primary)]">
            {record.book_title_latin || record.book_title_arabic || `Record ${record.id}`}
          </h2>
          <p className="font-mono text-xs text-[var(--ink-secondary)]">ID: {record.id}</p>
        </div>

        {record.imported_passage_id && (
          <Link
            href={`/references/${record.imported_passage_id}`}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--accent-primary)] px-3.5 py-2 text-xs font-semibold text-white transition-opacity hover:opacity-90"
          >
            Open Living Reference
            <span aria-hidden="true">&rarr;</span>
          </Link>
        )}
      </div>

      {feedback && (
        <div
          role={feedback.type === "error" ? "alert" : "status"}
          className={`rounded-lg border px-4 py-3 text-xs font-medium ${
            feedback.type === "error"
              ? "border-red-200 bg-red-50 text-red-900"
              : "border-[var(--accent-primary)]/30 bg-[var(--accent-subtle)] text-[var(--accent-primary)]"
          }`}
        >
          {feedback.text}
        </div>
      )}

      {record.correction_notes && (
        <div
          data-testid="correction-notes-banner"
          className="rounded-lg border border-amber-300/70 bg-amber-50/70 px-4 py-3 text-xs text-amber-950"
        >
          <p className="font-semibold">Latest Correction Notes</p>
          <p className="mt-1">{record.correction_notes}</p>
        </div>
      )}

      {/* Immutable Original Arabic Text */}
      <section aria-label="Immutable original Arabic text" className="space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-primary)]">
            Original Arabic Text
          </h3>
          <span
            data-testid="immutable-arabic-badge"
            className="rounded-full border border-amber-600/30 bg-amber-50 px-2.5 py-0.5 text-[11px] font-semibold text-amber-900"
          >
            Immutable · Read-Only
          </span>
        </div>
        <div className="rounded-xl border border-[var(--surface-border)] bg-[var(--surface-paper)] p-4">
          <p
            dir="rtl"
            lang="ar"
            data-testid="immutable-arabic-text"
            className="font-arabic text-right text-xl text-[var(--ink-primary)]"
          >
            {record.original_arabic_text}
          </p>
        </div>
      </section>

      {/* 5 Independent Verification Gates & Editable Metadata */}
      <form onSubmit={handleSaveValidation} className="space-y-5 border-t border-[var(--surface-border)] pt-5">
        <div>
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-primary)]">
            5 Independent Verification Gates
          </h3>
          <div className="mt-3 grid gap-2.5 sm:grid-cols-2">
            <label className="flex items-center gap-2.5 rounded-lg border border-[var(--surface-border)] bg-[var(--surface-bg)] px-3 py-2.5 text-xs font-medium text-[var(--ink-primary)]">
              <input
                type="checkbox"
                checked={sourceMetadataVerified}
                onChange={(e) => setSourceMetadataVerified(e.target.checked)}
              />
              <span>Source metadata verified</span>
            </label>

            <label className="flex items-center gap-2.5 rounded-lg border border-[var(--surface-border)] bg-[var(--surface-bg)] px-3 py-2.5 text-xs font-medium text-[var(--ink-primary)]">
              <input
                type="checkbox"
                checked={textTranscriptionVerified}
                onChange={(e) => setTextTranscriptionVerified(e.target.checked)}
              />
              <span>Arabic transcription verified</span>
            </label>

            <label className="flex items-center gap-2.5 rounded-lg border border-[var(--surface-border)] bg-[var(--surface-bg)] px-3 py-2.5 text-xs font-medium text-[var(--ink-primary)]">
              <input
                type="checkbox"
                checked={translationVerified}
                onChange={(e) => setTranslationVerified(e.target.checked)}
              />
              <span>Translation verified</span>
            </label>

            <label className="flex items-center gap-2.5 rounded-lg border border-[var(--surface-border)] bg-[var(--surface-bg)] px-3 py-2.5 text-xs font-medium text-[var(--ink-primary)]">
              <input
                type="checkbox"
                checked={scholarlyAttributionVerified}
                onChange={(e) => setScholarlyAttributionVerified(e.target.checked)}
              />
              <span>Scholarly attribution verified</span>
            </label>
          </div>

          <div className="mt-3 grid gap-3 sm:grid-cols-2">
            <div>
              <label
                htmlFor="detail-license-status"
                className="block text-xs font-medium text-[var(--ink-secondary)]"
              >
                License Status (Gate 5)
              </label>
              <select
                id="detail-license-status"
                value={licenseStatus}
                onChange={(e) => setLicenseStatus(e.target.value as LicenseStatus)}
                className="mt-1 w-full rounded-lg border border-[var(--surface-border)] bg-[var(--surface-bg)] px-3 py-2 text-xs font-medium text-[var(--ink-primary)]"
              >
                {LICENSE_STATUS_OPTIONS.map((opt) => (
                  <option key={opt.id} value={opt.id}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="detail-license-evidence"
                className="block text-xs font-medium text-[var(--ink-secondary)]"
              >
                License Evidence / Clearance Reference
              </label>
              <input
                id="detail-license-evidence"
                type="text"
                value={licenseEvidence}
                onChange={(e) => setLicenseEvidence(e.target.value)}
                placeholder="e.g. Public domain / publisher permission memo"
                className="mt-1 w-full rounded-lg border border-[var(--surface-border)] bg-[var(--surface-paper)] px-3 py-2 text-xs text-[var(--ink-primary)]"
              />
            </div>
          </div>
        </div>

        {/* Editable Indonesian Translation & Bibliographic Metadata */}
        <div className="space-y-3 border-t border-[var(--surface-border)] pt-4">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--ink-secondary)]">
            Indonesian Translation &amp; Bibliographic Metadata
          </h3>

          <div>
            <label
              htmlFor="detail-indonesian-translation"
              className="block text-xs font-medium text-[var(--ink-secondary)]"
            >
              Indonesian Translation
            </label>
            <textarea
              id="detail-indonesian-translation"
              rows={3}
              value={indonesianTranslation}
              onChange={(e) => setIndonesianTranslation(e.target.value)}
              className="mt-1 w-full rounded-lg border border-[var(--surface-border)] bg-[var(--surface-paper)] px-3 py-2 text-sm text-[var(--ink-primary)]"
            />
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label
                htmlFor="detail-book-title-latin"
                className="block text-xs font-medium text-[var(--ink-secondary)]"
              >
                Book Title (Latin)
              </label>
              <input
                id="detail-book-title-latin"
                type="text"
                value={bookTitleLatin}
                onChange={(e) => setBookTitleLatin(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--surface-border)] bg-[var(--surface-paper)] px-3 py-2 text-xs text-[var(--ink-primary)]"
              />
            </div>

            <div>
              <label
                htmlFor="detail-book-title-arabic"
                className="block text-xs font-medium text-[var(--ink-secondary)]"
              >
                Book Title (Arabic)
              </label>
              <input
                id="detail-book-title-arabic"
                type="text"
                dir="rtl"
                lang="ar"
                value={bookTitleArabic}
                onChange={(e) => setBookTitleArabic(e.target.value)}
                className="font-arabic mt-1 w-full rounded-lg border border-[var(--surface-border)] bg-[var(--surface-paper)] px-3 py-2 text-right text-sm text-[var(--ink-primary)]"
              />
            </div>

            <div>
              <label
                htmlFor="detail-author-name"
                className="block text-xs font-medium text-[var(--ink-secondary)]"
              >
                Author
              </label>
              <input
                id="detail-author-name"
                type="text"
                value={authorName}
                onChange={(e) => setAuthorName(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--surface-border)] bg-[var(--surface-paper)] px-3 py-2 text-xs text-[var(--ink-primary)]"
              />
            </div>

            <div>
              <label
                htmlFor="detail-madhhab"
                className="block text-xs font-medium text-[var(--ink-secondary)]"
              >
                Madhhab
              </label>
              <select
                id="detail-madhhab"
                value={madhhab}
                onChange={(e) => setMadhhab(e.target.value as AdminMadhhab | "")}
                className="mt-1 w-full rounded-lg border border-[var(--surface-border)] bg-[var(--surface-bg)] px-3 py-2 text-xs text-[var(--ink-primary)]"
              >
                <option value="">Unspecified</option>
                {ADMIN_MADHHAB_OPTIONS.map((opt) => (
                  <option key={opt.id} value={opt.id}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="detail-edition"
                className="block text-xs font-medium text-[var(--ink-secondary)]"
              >
                Edition Identifier
              </label>
              <input
                id="detail-edition"
                type="text"
                value={editionIdentifier}
                onChange={(e) => setEditionIdentifier(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--surface-border)] bg-[var(--surface-paper)] px-3 py-2 text-xs text-[var(--ink-primary)]"
              />
            </div>

            <div>
              <label
                htmlFor="detail-publisher"
                className="block text-xs font-medium text-[var(--ink-secondary)]"
              >
                Publisher
              </label>
              <input
                id="detail-publisher"
                type="text"
                value={publisher}
                onChange={(e) => setPublisher(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--surface-border)] bg-[var(--surface-paper)] px-3 py-2 text-xs text-[var(--ink-primary)]"
              />
            </div>

            <div>
              <label
                htmlFor="detail-volume"
                className="block text-xs font-medium text-[var(--ink-secondary)]"
              >
                Volume Number
              </label>
              <input
                id="detail-volume"
                type="number"
                min={1}
                value={volumeNumber}
                onChange={(e) => setVolumeNumber(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--surface-border)] bg-[var(--surface-paper)] px-3 py-2 text-xs text-[var(--ink-primary)]"
              />
            </div>

            <div>
              <label
                htmlFor="detail-printed-page"
                className="block text-xs font-medium text-[var(--ink-secondary)]"
              >
                Printed Page Label
              </label>
              <input
                id="detail-printed-page"
                type="text"
                value={printedPageLabel}
                onChange={(e) => setPrintedPageLabel(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--surface-border)] bg-[var(--surface-paper)] px-3 py-2 text-xs text-[var(--ink-primary)]"
              />
            </div>
          </div>

          <div className="flex justify-end pt-2">
            <button
              type="submit"
              disabled={busyAction !== null}
              className="rounded-lg bg-[var(--accent-primary)] px-4 py-2 text-xs font-semibold text-white transition-opacity hover:opacity-90 disabled:opacity-50"
            >
              {busyAction === "validation" ? "Saving..." : "Save Validation & Metadata"}
            </button>
          </div>
        </div>
      </form>

      {/* Reviewer Decisions & Controlled Import */}
      <section
        aria-label="Reviewer decision and controlled import"
        className="space-y-4 border-t border-[var(--surface-border)] pt-5"
      >
        <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-primary)]">
          Reviewer Decision &amp; Controlled Import
        </h3>

        <div>
          <label
            htmlFor="reviewer-decision-notes"
            className="block text-xs font-medium text-[var(--ink-secondary)]"
          >
            Reviewer Notes (recorded in audit log &amp; correction notes)
          </label>
          <textarea
            id="reviewer-decision-notes"
            rows={2}
            value={decisionNotes}
            onChange={(e) => setDecisionNotes(e.target.value)}
            placeholder="Add scholarly rationale or requested corrections..."
            className="mt-1 w-full rounded-lg border border-[var(--surface-border)] bg-[var(--surface-paper)] px-3 py-2 text-xs text-[var(--ink-primary)]"
          />
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={busyAction !== null}
              onClick={() => void handleDecision("approved")}
              className="rounded-lg bg-[var(--accent-primary)] px-3.5 py-2 text-xs font-semibold text-white transition-opacity hover:opacity-90 disabled:opacity-50"
            >
              {busyAction === "approved" ? "Approving..." : "Approve"}
            </button>
            <button
              type="button"
              disabled={busyAction !== null}
              onClick={() => void handleDecision("correction_requested")}
              className="rounded-lg border border-amber-500/60 bg-amber-50 px-3.5 py-2 text-xs font-semibold text-amber-900 transition-colors hover:bg-amber-100 disabled:opacity-50"
            >
              {busyAction === "correction_requested" ? "Requesting..." : "Request Correction"}
            </button>
            <button
              type="button"
              disabled={busyAction !== null}
              onClick={() => void handleDecision("rejected")}
              className="rounded-lg border border-red-300 bg-red-50 px-3.5 py-2 text-xs font-semibold text-red-900 transition-colors hover:bg-red-100 disabled:opacity-50"
            >
              {busyAction === "rejected" ? "Rejecting..." : "Reject"}
            </button>
          </div>

          <button
            type="button"
            disabled={busyAction !== null || isImported}
            onClick={() => void handleImport()}
            className="rounded-lg border border-[var(--accent-primary)] bg-white px-4 py-2 text-xs font-semibold text-[var(--accent-primary)] transition-colors hover:bg-[var(--accent-subtle)] disabled:cursor-not-allowed disabled:opacity-50"
          >
            {isImported
              ? "Imported to Knowledge Base"
              : busyAction === "import"
                ? "Importing..."
                : "Import to Knowledge Base"}
          </button>
        </div>
      </section>

      {/* Audit History Timeline */}
      <section
        aria-label="Audit history"
        className="space-y-3 border-t border-[var(--surface-border)] pt-5"
      >
        <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--ink-secondary)]">
          Audit History
        </h3>

        {loadingAudit ? (
          <p className="text-xs text-[var(--ink-secondary)]">Loading audit trail&hellip;</p>
        ) : auditEvents.length === 0 ? (
          <p className="text-xs italic text-[var(--ink-secondary)]">
            No audit events recorded yet for this staging record.
          </p>
        ) : (
          <ol data-testid="audit-history-list" className="space-y-2">
            {auditEvents.map((event) => (
              <li
                key={event.id}
                className="rounded-lg border border-[var(--surface-border)] bg-[var(--surface-bg)] px-3.5 py-2.5 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-[var(--ink-primary)]">
                    {event.event_type}
                  </span>
                  <span className="font-mono text-[11px] text-[var(--ink-secondary)]">
                    {event.created_at}
                  </span>
                </div>
                <p className="mt-1 text-[11px] text-[var(--ink-secondary)]">
                  Actor: {event.actor_type}
                  {event.actor_id ? ` (${event.actor_id})` : ""}
                </p>
                {event.payload && typeof event.payload.notes === "string" && (
                  <p className="mt-1 text-xs text-[var(--ink-primary)]">
                    Notes: {event.payload.notes}
                  </p>
                )}
              </li>
            ))}
          </ol>
        )}
      </section>
    </div>
  );
}
