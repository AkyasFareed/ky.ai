import Link from "next/link";

import type { VerificationBreakdown } from "@/lib/references";
import { formatMadhhabLabel, type RetrievalResultItem } from "@/lib/retrieval";

interface EvidenceResultCardProps {
  result: RetrievalResultItem;
  rank?: number;
}

const VERIFICATION_BADGES: ReadonlyArray<{
  key: keyof VerificationBreakdown;
  label: string;
  verifiedText: string;
}> = [
  { key: "source_metadata_verified", label: "Source metadata", verifiedText: "Verified" },
  {
    key: "arabic_transcription_verified",
    label: "Arabic transcription",
    verifiedText: "Verified",
  },
  { key: "translation_verified", label: "Translation", verifiedText: "Verified" },
  {
    key: "scholarly_attribution_verified",
    label: "Scholarly attribution",
    verifiedText: "Verified",
  },
  { key: "license_approved", label: "License", verifiedText: "Approved" },
];

function formatMethodLabel(method: string): string {
  const normalized = method.toLowerCase();
  if (normalized === "lexical") return "Lexical";
  if (normalized === "semantic") return "Semantic";
  return method;
}

export function EvidenceResultCard({ result, rank }: EvidenceResultCardProps) {
  const hasVerifiedTranslation = Boolean(
    result.verification.translation_verified && result.indonesian_translation,
  );
  const referenceHref = result.living_reference_path || `/references/${result.passage_id}`;

  const provenanceParts: Array<{ label: string; value: string }> = [];
  if (result.source_name) {
    provenanceParts.push({ label: "Source", value: result.source_name });
  }
  if (result.edition_identifier) {
    provenanceParts.push({ label: "Edition", value: result.edition_identifier });
  }
  if (result.volume_number !== null) {
    provenanceParts.push({ label: "Volume", value: String(result.volume_number) });
  }
  if (result.printed_page_labels.length > 0) {
    provenanceParts.push({
      label: "Printed Page",
      value: result.printed_page_labels.join(", "),
    });
  }
  if (result.locator_value) {
    provenanceParts.push({
      label: result.locator_type ? `Locator (${result.locator_type})` : "Locator",
      value: result.locator_value,
    });
  }

  return (
    <article
      data-testid={`evidence-card-${result.passage_id}`}
      className="rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-5 shadow-xs"
    >
      {/* Card Header: Rank, Madhhab, Retrieval Attribution & Score */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--surface-border)] pb-3">
        <div className="flex flex-wrap items-center gap-2">
          {typeof rank === "number" && (
            <span className="inline-flex h-6 min-w-6 items-center justify-center rounded-md bg-[var(--surface-subtle)] px-1.5 text-xs font-semibold text-[var(--ink-primary)]">
              #{rank}
            </span>
          )}
          <span
            data-testid={`madhhab-badge-${result.passage_id}`}
            className="rounded-full bg-[var(--accent-subtle)] px-2.5 py-0.5 text-xs font-medium text-[var(--accent-primary)]"
          >
            {formatMadhhabLabel(result.madhhab)}
          </span>
          {result.source_type && (
            <span className="rounded-full bg-[var(--surface-subtle)] px-2.5 py-0.5 text-xs text-[var(--ink-secondary)]">
              {result.source_type.replace(/_/g, " ")}
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-1.5 text-xs">
          {result.retrieval_methods.map((method) => (
            <span
              key={method}
              className="rounded-md border border-[var(--surface-border)] bg-[var(--surface-bg)] px-2 py-0.5 font-medium text-[var(--ink-secondary)]"
            >
              {formatMethodLabel(method)}
            </span>
          ))}
          <span
            data-testid={`score-badge-${result.passage_id}`}
            className="rounded-md bg-[var(--surface-subtle)] px-2 py-0.5 font-mono text-xs font-medium text-[var(--ink-primary)]"
          >
            Score {result.final_score.toFixed(3)}
          </span>
        </div>
      </div>

      {/* Original Arabic Passage */}
      <div className="mt-4 rounded-xl border border-[var(--surface-border)] bg-[var(--surface-paper)] p-4">
        <p
          dir="rtl"
          lang="ar"
          data-testid={`evidence-arabic-${result.passage_id}`}
          className="font-arabic text-right text-xl text-[var(--ink-primary)]"
        >
          {result.original_arabic_text}
        </p>
      </div>

      {/* Verified-only Indonesian Translation */}
      <div
        data-testid={`evidence-translation-${result.passage_id}`}
        className="mt-3 rounded-lg border border-[var(--surface-border)] bg-[var(--surface-bg)] px-4 py-3"
      >
        {hasVerifiedTranslation ? (
          <>
            <p className="text-[11px] font-semibold uppercase tracking-wide text-[var(--accent-primary)]">
              Verified Indonesian Translation
            </p>
            <p className="mt-1 text-sm leading-relaxed text-[var(--ink-primary)]">
              {result.indonesian_translation}
            </p>
          </>
        ) : (
          <p className="text-xs italic text-[var(--ink-secondary)]">
            Verified translation unavailable
          </p>
        )}
      </div>

      {/* Bibliographic Provenance */}
      <div className="mt-4 space-y-2 border-t border-[var(--surface-border)] pt-3">
        {(result.book_title_latin || result.book_title_arabic) && (
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            {result.book_title_latin && (
              <h3 className="text-sm font-semibold text-[var(--ink-primary)]">
                {result.book_title_latin}
              </h3>
            )}
            {result.book_title_arabic && (
              <p
                dir="rtl"
                lang="ar"
                className="font-arabic text-right text-base text-[var(--ink-primary)]"
              >
                {result.book_title_arabic}
              </p>
            )}
          </div>
        )}

        {provenanceParts.length > 0 && (
          <dl className="flex flex-wrap gap-x-5 gap-y-1.5 text-xs">
            {provenanceParts.map((item) => (
              <div key={item.label} className="flex items-center gap-1.5">
                <dt className="text-[var(--ink-secondary)]">{item.label}:</dt>
                <dd className="font-medium text-[var(--ink-primary)]">{item.value}</dd>
              </div>
            ))}
          </dl>
        )}

        {(result.lexical_score !== null ||
          result.semantic_similarity !== null ||
          result.lexical_match_types.length > 0) && (
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-[var(--ink-secondary)]">
            {result.lexical_score !== null && (
              <span>Lexical: {result.lexical_score.toFixed(3)}</span>
            )}
            {result.semantic_similarity !== null && (
              <span>Semantic: {result.semantic_similarity.toFixed(3)}</span>
            )}
            {result.lexical_match_types.length > 0 && (
              <span>Match: {result.lexical_match_types.join(", ")}</span>
            )}
          </div>
        )}
      </div>

      {/* Distinct Verification Badges */}
      <div className="mt-4 border-t border-[var(--surface-border)] pt-3">
        <p className="text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-secondary)]">
          Verification Status
        </p>
        <ul
          data-testid={`verification-badges-${result.passage_id}`}
          className="mt-2 flex flex-wrap gap-2"
        >
          {VERIFICATION_BADGES.map(({ key, label, verifiedText }) => {
            const passed = result.verification[key];
            return (
              <li
                key={key}
                className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs ${
                  passed
                    ? "border-[var(--accent-primary)]/25 bg-[var(--accent-subtle)] text-[var(--accent-primary)]"
                    : "border-[var(--surface-border)] bg-[var(--surface-bg)] text-[var(--ink-secondary)]"
                }`}
              >
                <span>{label}:</span>
                <span className="font-semibold">{passed ? verifiedText : "Pending"}</span>
              </li>
            );
          })}
        </ul>
      </div>

      {/* Footer Action: Direct Link to Living Reference */}
      <div className="mt-4 flex flex-wrap items-center justify-end border-t border-[var(--surface-border)] pt-3">
        <Link
          href={referenceHref}
          className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--accent-primary)] px-3.5 py-2 text-xs font-semibold text-white transition-opacity hover:opacity-90"
        >
          Open Living Reference
          <span aria-hidden="true">&rarr;</span>
        </Link>
      </div>
    </article>
  );
}
