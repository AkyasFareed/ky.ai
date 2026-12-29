import Link from "next/link";

import type { VerificationBreakdown } from "@/lib/references";
import {
  describeReviewLevel,
  formatMadhhabLabel,
  formatSourceTypeLabel,
  type RetrievalResultItem,
} from "@/lib/retrieval";

interface EvidenceResultCardProps {
  result: RetrievalResultItem;
  rank?: number;
}

const VERIFICATION_BADGES: ReadonlyArray<{
  key: keyof VerificationBreakdown;
  label: string;
  verifiedText: string;
}> = [
  { key: "source_metadata_verified", label: "Judul, pengarang & halaman", verifiedText: "✔ Sudah benar" },
  {
    key: "arabic_transcription_verified",
    label: "Teks Arab sama dengan kitab",
    verifiedText: "✔ Sudah dicek",
  },
  { key: "translation_verified", label: "Terjemahan", verifiedText: "✔ Sudah benar" },
  {
    key: "scholarly_attribution_verified",
    label: "Isi hukum & penisbatan",
    verifiedText: "✔ Diperiksa ulama",
  },
  { key: "license_approved", label: "Izin tampil publik", verifiedText: "✔ Boleh" },
];

function formatMethodLabel(method: string): string {
  const normalized = method.toLowerCase();
  if (normalized === "lexical") return "Kata kunci";
  if (normalized === "semantic") return "Kemiripan makna";
  return method;
}

export function EvidenceResultCard({ result, rank }: EvidenceResultCardProps) {
  const hasVerifiedTranslation = Boolean(
    result.verification.translation_verified && result.indonesian_translation,
  );
  const referenceHref = result.living_reference_path || `/references/${result.passage_id}`;
  const sourceTypeLabel = formatSourceTypeLabel(result.source_type);
  const review = describeReviewLevel(result.review_level);

  const provenanceParts: Array<{ label: string; value: string }> = [];
  if (result.source_name) {
    provenanceParts.push({ label: "Sumber", value: result.source_name });
  }
  if (result.edition_identifier) {
    provenanceParts.push({ label: "Cetakan", value: result.edition_identifier });
  }
  if (result.volume_number !== null) {
    provenanceParts.push({ label: "Juz", value: String(result.volume_number) });
  }
  if (result.printed_page_labels.length > 0) {
    provenanceParts.push({
      label: "Halaman",
      value: result.printed_page_labels.join(", "),
    });
  }
  if (result.locator_value) {
    provenanceParts.push({
      label: "Letak",
      value: result.locator_value,
    });
  }

  return (
    <article
      data-testid={`evidence-card-${result.passage_id}`}
      className="rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-5 shadow-xs"
    >
      {/* Card Header: Rank, Madhhab, Source Type & Review Level */}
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
          {sourceTypeLabel && (
            <span
              data-testid={`source-type-badge-${result.passage_id}`}
              className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
                result.source_type === "community_qa"
                  ? "border border-amber-300 bg-amber-50 text-amber-900"
                  : "bg-[var(--surface-subtle)] text-[var(--ink-secondary)]"
              }`}
            >
              {sourceTypeLabel}
            </span>
          )}
          {review && (
            <span
              data-testid={`review-level-badge-${result.passage_id}`}
              title={review.description}
              className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${review.className}`}
            >
              {review.label}
            </span>
          )}
        </div>

      </div>

      {/* Original Arabic Passage */}
      <div className="mt-4 rounded-xl border border-[var(--surface-border)] bg-[var(--surface-paper)] p-4">
        <p
          dir="rtl"
          lang="ar"
          data-testid={`evidence-arabic-${result.passage_id}`}
          className="font-arabic arabic-text text-right text-[var(--ink-primary)]"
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
            <p className="text-sm font-semibold text-[var(--accent-primary)]">
              Terjemah (sudah diperiksa)
            </p>
            <p className="mt-1 text-base leading-relaxed text-[var(--ink-primary)]">
              {result.indonesian_translation}
            </p>
          </>
        ) : (
          <p className="text-sm italic text-[var(--ink-secondary)]">
            Terjemahan yang sudah diperiksa belum tersedia
          </p>
        )}
      </div>

      {/* Bibliographic Provenance */}
      <div className="mt-4 space-y-2 border-t border-[var(--surface-border)] pt-3">
        {(result.book_title_latin || result.book_title_arabic) && (
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            {result.book_title_latin && (
              <h3 className="text-base font-semibold text-[var(--ink-primary)]">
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
          <dl className="flex flex-wrap gap-x-5 gap-y-1.5 text-sm">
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
          <details className="text-xs text-[var(--ink-secondary)]">
            <summary className="cursor-pointer select-none py-1">Detail pencarian</summary>
            <div className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1">
              {result.retrieval_methods.length > 0 && (
                <span>Cara ditemukan: {result.retrieval_methods.map(formatMethodLabel).join(", ")}</span>
              )}
              <span data-testid={`score-badge-${result.passage_id}`}>
                Skor: {result.final_score.toFixed(3)}
              </span>
              {result.lexical_score !== null && (
                <span>Kata kunci: {result.lexical_score.toFixed(3)}</span>
              )}
              {result.semantic_similarity !== null && (
                <span>Kemiripan makna: {result.semantic_similarity.toFixed(3)}</span>
              )}
            </div>
          </details>
        )}
      </div>

      {/* Distinct Verification Badges */}
      <div className="mt-4 border-t border-[var(--surface-border)] pt-3">
        <p className="text-sm font-semibold text-[var(--ink-secondary)]">
          Status pemeriksaan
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
                <span className="font-semibold">{passed ? verifiedText : "Belum diperiksa"}</span>
              </li>
            );
          })}
        </ul>
      </div>

      {/* Footer Action: Direct Link to Living Reference */}
      <div className="mt-4 flex flex-wrap items-center justify-end border-t border-[var(--surface-border)] pt-3">
        <Link
          href={referenceHref}
          className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--accent-primary)] px-3.5 py-2 text-xs font-semibold text-[var(--on-accent)] transition-opacity hover:opacity-90"
        >
          Lihat halaman kitab
          <span aria-hidden="true">&rarr;</span>
        </Link>
      </div>
    </article>
  );
}
