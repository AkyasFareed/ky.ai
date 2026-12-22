import type { BibliographicMetadata, VerificationBreakdown } from "@/lib/references";

interface BibliographicPanelProps {
  bibliographic: BibliographicMetadata;
  verification: VerificationBreakdown;
}

const VERIFICATION_ITEMS: Array<{
  key: keyof VerificationBreakdown;
  label: string;
}> = [
  { key: "source_metadata_verified", label: "Source metadata verified" },
  { key: "arabic_transcription_verified", label: "Arabic transcription verified" },
  { key: "translation_verified", label: "Translation verified" },
  { key: "scholarly_attribution_verified", label: "Scholarly attribution verified" },
  { key: "license_approved", label: "License approved" },
];

export function BibliographicPanel({
  bibliographic,
  verification,
}: BibliographicPanelProps) {
  const metadataRows: Array<{ label: string; value: string | number | null }> = [
    { label: "Book Title", value: bibliographic.title_latin },
    { label: "Arabic Title", value: bibliographic.title_arabic },
    { label: "Author", value: bibliographic.author_latin ?? bibliographic.author_arabic },
    { label: "Publisher / Institution", value: bibliographic.publisher ?? bibliographic.institution_or_publisher },
    { label: "Edition", value: bibliographic.edition_identifier },
    { label: "Publication Year", value: bibliographic.publication_year },
    { label: "Volume", value: bibliographic.volume_number },
    {
      label: "Printed Page",
      value:
        bibliographic.printed_page_labels.length > 0
          ? bibliographic.printed_page_labels.join(", ")
          : null,
    },
    { label: "Document Locator", value: bibliographic.locator_value },
    { label: "Madhhab", value: bibliographic.madhhab },
  ].filter((row) => row.value !== null && row.value !== "");

  return (
    <section
      aria-label="Bibliographic Details and Verification Status"
      className="rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-5"
    >
      <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-primary)]">
        Bibliographic Details &amp; Provenance
      </h2>

      <dl className="mt-4 grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
        {metadataRows.map((row) => (
          <div key={row.label}>
            <dt className="text-xs text-[var(--ink-secondary)]">{row.label}</dt>
            <dd
              dir={row.label === "Arabic Title" ? "rtl" : undefined}
              lang={row.label === "Arabic Title" ? "ar" : undefined}
              className={`mt-0.5 font-medium text-[var(--ink-primary)] ${
                row.label === "Arabic Title" ? "font-arabic text-right text-base" : ""
              }`}
            >
              {String(row.value)}
            </dd>
          </div>
        ))}
      </dl>

      <div className="mt-5 border-t border-[var(--surface-border)] pt-4">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--ink-secondary)]">
          Verification Breakdown
        </h3>
        <ul className="mt-3 grid gap-2 sm:grid-cols-2" data-testid="verification-breakdown-list">
          {VERIFICATION_ITEMS.map(({ key, label }) => {
            const passed = verification[key];
            return (
              <li
                key={key}
                className="flex items-center justify-between rounded-lg border border-[var(--surface-border)] bg-[var(--surface-bg)] px-3 py-2 text-xs"
              >
                <span className="text-[var(--ink-primary)]">{label}</span>
                <span
                  className={`rounded-full px-2 py-0.5 font-medium ${
                    passed
                      ? "bg-[var(--accent-subtle)] text-[var(--accent-primary)]"
                      : "bg-stone-200 text-stone-700"
                  }`}
                >
                  {passed ? "Yes" : "Pending"}
                </span>
              </li>
            );
          })}
        </ul>
      </div>
    </section>
  );
}
