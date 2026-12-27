import type { BibliographicMetadata, VerificationBreakdown } from "@/lib/references";
import { formatMadhhabLabel, formatSourceTypeLabel } from "@/lib/retrieval";

const ARABIC_TITLE_LABEL = "Judul Arab";

interface BibliographicPanelProps {
  bibliographic: BibliographicMetadata;
  verification: VerificationBreakdown;
}

const VERIFICATION_ITEMS: Array<{
  key: keyof VerificationBreakdown;
  label: string;
}> = [
  { key: "source_metadata_verified", label: "Judul, pengarang & halaman sudah benar" },
  { key: "arabic_transcription_verified", label: "Teks Arab sama persis dengan kitab" },
  { key: "translation_verified", label: "Terjemahan sudah benar" },
  { key: "scholarly_attribution_verified", label: "Isi hukum & penisbatan sudah diperiksa ulama" },
  { key: "license_approved", label: "Boleh ditampilkan ke publik" },
];

export function BibliographicPanel({
  bibliographic,
  verification,
}: BibliographicPanelProps) {
  const metadataRows: Array<{ label: string; value: string | number | null }> = [
    { label: "Judul kitab", value: bibliographic.title_latin },
    { label: ARABIC_TITLE_LABEL, value: bibliographic.title_arabic },
    { label: "Pengarang", value: bibliographic.author_latin ?? bibliographic.author_arabic },
    { label: "Penerbit / lembaga", value: bibliographic.publisher ?? bibliographic.institution_or_publisher },
    { label: "Cetakan", value: bibliographic.edition_identifier },
    { label: "Tahun terbit", value: bibliographic.publication_year },
    { label: "Juz", value: bibliographic.volume_number },
    {
      label: "Halaman",
      value:
        bibliographic.printed_page_labels.length > 0
          ? bibliographic.printed_page_labels.join(", ")
          : null,
    },
    { label: "Letak dalam dokumen", value: bibliographic.locator_value },
    { label: "Madzhab", value: bibliographic.madhhab ? formatMadhhabLabel(bibliographic.madhhab) : null },
    { label: "Jenis sumber", value: formatSourceTypeLabel(bibliographic.source_type) },
  ].filter((row) => row.value !== null && row.value !== "");

  return (
    <section
      aria-label="Keterangan kitab dan status pemeriksaan"
      className="rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-5"
    >
      <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-primary)]">
        Keterangan kitab
      </h2>

      <dl className="mt-4 grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
        {metadataRows.map((row) => (
          <div key={row.label}>
            <dt className="text-xs text-[var(--ink-secondary)]">{row.label}</dt>
            <dd
              dir={row.label === ARABIC_TITLE_LABEL ? "rtl" : undefined}
              lang={row.label === ARABIC_TITLE_LABEL ? "ar" : undefined}
              className={`mt-0.5 font-medium text-[var(--ink-primary)] ${
                row.label === ARABIC_TITLE_LABEL ? "font-arabic text-right text-xl" : ""
              }`}
            >
              {String(row.value)}
            </dd>
          </div>
        ))}
      </dl>

      <div className="mt-5 border-t border-[var(--surface-border)] pt-4">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--ink-secondary)]">
          Status pemeriksaan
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
                  {passed ? "✔ Ya" : "Belum diperiksa"}
                </span>
              </li>
            );
          })}
        </ul>
      </div>
    </section>
  );
}
