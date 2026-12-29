"use client";

import Link from "next/link";
import { useId, useState } from "react";

import { describeEvidence, resolveAnswerMode } from "@/components/chat/evidence";
import type { AnswerCitation, AskQuestionResponse } from "@/lib/answers";
import {
  containsArabicScript,
  describeReviewLevel,
  formatMadhhabLabel,
  formatSourceTypeLabel,
} from "@/lib/retrieval";

interface AnswerCardProps {
  response: AskQuestionResponse;
  turnNumber?: number;
}

const DEFAULT_ESCALATION_TITLE =
  "Untuk kasus Anda, silakan bertanya langsung kepada kyai/ustadz setempat";

function formatLocation(citation: AnswerCitation): string {
  return [
    citation.volume_number !== null && citation.volume_number !== undefined
      ? `Juz ${citation.volume_number}`
      : null,
    citation.printed_page_labels?.length ? `hal. ${citation.printed_page_labels.join(", ")}` : null,
    citation.locator_value || null,
  ]
    .filter(Boolean)
    .join(", ");
}

function CitationItem({ citation, index }: { citation: AnswerCitation; index: number }) {
  const [expanded, setExpanded] = useState(false);
  const panelId = useId();
  const referenceHref = citation.living_reference_path || `/references/${citation.passage_id}`;
  const hasVerifiedTranslation = Boolean(
    citation.translation_verified && citation.indonesian_translation,
  );
  const sourceTypeLabel = formatSourceTypeLabel(citation.source_type);
  const review = describeReviewLevel(citation.review_level);
  const location = formatLocation(citation);
  const title = citation.book_title_latin || citation.source_name || "Rujukan";

  return (
    <article
      data-testid={`citation-card-${citation.passage_id}`}
      className="rounded-xl border border-[var(--surface-border)] bg-[var(--surface-bg)] p-4"
    >
      <div className="space-y-1.5">
        <div className="flex flex-wrap items-baseline gap-2">
          <span className="text-sm font-semibold text-[var(--ink-secondary)]">[{index + 1}]</span>
          <h4 className="text-base font-semibold text-[var(--ink-primary)]">{title}</h4>
          {location && <span className="text-sm text-[var(--ink-secondary)]">{location}</span>}
        </div>

        {citation.book_title_arabic && (
          <p dir="rtl" lang="ar" className="font-arabic text-right text-xl text-[var(--ink-primary)]">
            {citation.book_title_arabic}
          </p>
        )}

        <div className="flex flex-wrap items-center gap-2 text-xs">
          {citation.madhhab && (
            <span className="rounded-full bg-[var(--accent-subtle)] px-2.5 py-0.5 font-medium text-[var(--accent-primary)]">
              Madzhab {formatMadhhabLabel(citation.madhhab)}
            </span>
          )}
          {sourceTypeLabel && (
            <span
              data-testid={`citation-source-type-${citation.passage_id}`}
              className={`rounded-full px-2.5 py-0.5 font-medium ${
                citation.source_type === "community_qa"
                  ? "border border-amber-300 bg-amber-50 text-amber-900"
                  : "bg-[var(--surface-subtle)] text-[var(--ink-secondary)]"
              }`}
            >
              {sourceTypeLabel}
            </span>
          )}
          {review && (
            <span
              data-testid={`citation-review-${citation.passage_id}`}
              title={review.description}
              className={`rounded-full border px-2.5 py-0.5 font-medium ${review.className}`}
            >
              {review.label}
            </span>
          )}
        </div>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <button
          type="button"
          aria-expanded={expanded}
          aria-controls={panelId}
          onClick={() => setExpanded((prev) => !prev)}
          className="min-h-10 rounded-lg border border-[var(--surface-border)] bg-[var(--surface-card)] px-3 py-2 text-sm font-medium text-[var(--ink-primary)] transition-colors hover:bg-[var(--surface-subtle)]"
        >
          {expanded ? "Sembunyikan teks Arab" : "Lihat teks Arab asli"}
        </button>
        <Link
          href={referenceHref}
          className="inline-flex min-h-10 items-center gap-1 rounded-lg bg-[var(--accent-primary)] px-3 py-2 text-sm font-semibold text-[var(--on-accent)] transition-opacity hover:opacity-90"
        >
          Lihat halaman kitab
          <span aria-hidden="true">&rarr;</span>
        </Link>
      </div>

      {expanded && (
        <div
          id={panelId}
          data-testid={`citation-expanded-${citation.passage_id}`}
          className="mt-3 space-y-3 border-t border-[var(--surface-border)] pt-3"
        >
          <div className="rounded-lg border border-[var(--surface-border)] bg-[var(--surface-paper)] p-3.5">
            <p
              dir="rtl"
              lang="ar"
              data-testid={`citation-arabic-${citation.passage_id}`}
              className="font-arabic arabic-text text-right text-[var(--ink-primary)]"
            >
              {citation.original_arabic_text}
            </p>
          </div>

          {hasVerifiedTranslation ? (
            <div>
              <p className="text-sm font-semibold text-[var(--accent-primary)]">
                Terjemah (sudah diperiksa)
              </p>
              <p className="mt-1 text-base leading-relaxed text-[var(--ink-primary)]">
                {citation.indonesian_translation}
              </p>
            </div>
          ) : (
            <p className="text-sm italic text-[var(--ink-secondary)]">
              Terjemahan yang sudah diperiksa belum tersedia untuk kutipan ini.
            </p>
          )}
        </div>
      )}
    </article>
  );
}

function groupCitationsByMadhhab(citations: AnswerCitation[]) {
  const groups = new Map<string, Array<{ citation: AnswerCitation; index: number }>>();
  citations.forEach((citation, index) => {
    const key = citation.madhhab || "unknown";
    const bucket = groups.get(key) ?? [];
    bucket.push({ citation, index });
    groups.set(key, bucket);
  });
  return Array.from(groups.entries());
}

function FeedbackBar({ turnId }: { turnId: string }) {
  const [helpful, setHelpful] = useState(false);
  const [reportOpen, setReportOpen] = useState(false);
  const reportId = `${turnId}-laporan`;

  return (
    <div className="space-y-3 border-t border-[var(--surface-border)] pt-3">
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          aria-pressed={helpful}
          onClick={() => setHelpful((prev) => !prev)}
          className={`min-h-10 rounded-lg border px-3 py-2 text-sm font-medium transition-colors ${
            helpful
              ? "border-[var(--accent-primary)] bg-[var(--accent-subtle)] text-[var(--accent-primary)]"
              : "border-[var(--surface-border)] bg-[var(--surface-card)] text-[var(--ink-primary)] hover:bg-[var(--surface-subtle)]"
          }`}
        >
          <span aria-hidden="true">👍</span> Bermanfaat
        </button>
        <button
          type="button"
          aria-expanded={reportOpen}
          aria-controls={reportId}
          onClick={() => setReportOpen((prev) => !prev)}
          className="min-h-10 rounded-lg border border-[var(--surface-border)] bg-[var(--surface-card)] px-3 py-2 text-sm font-medium text-[var(--ink-primary)] hover:bg-[var(--surface-subtle)]"
        >
          <span aria-hidden="true">🚩</span> Laporkan kesalahan
        </button>
      </div>

      {helpful && (
        <p className="text-sm text-[var(--ink-secondary)]">
          Terima kasih. Penilaian ini belum dikirim ke server — fitur penilaian segera hadir.
        </p>
      )}

      {reportOpen && (
        <div
          id={reportId}
          data-testid="report-form"
          className="space-y-2 rounded-lg border border-[var(--surface-border)] bg-[var(--surface-bg)] p-3"
        >
          <p className="text-sm font-semibold text-[var(--ink-primary)]">Fitur laporan segera hadir</p>
          <p className="text-sm text-[var(--ink-secondary)]">
            Saat ini laporan belum bisa dikirim dan tidak disimpan di server. Anda boleh mencatat
            kesalahannya di bawah untuk diri sendiri, lalu menyampaikannya kepada pengelola Ky.ai.
          </p>
          <label htmlFor={`${reportId}-isi`} className="block text-sm font-medium text-[var(--ink-primary)]">
            Apa yang keliru?
          </label>
          <textarea
            id={`${reportId}-isi`}
            rows={3}
            className="w-full rounded-lg border border-[var(--surface-border)] bg-[var(--surface-card)] px-3 py-2 text-base"
            placeholder="Misalnya: halaman kitabnya salah, terjemahannya kurang tepat…"
          />
          <button
            type="button"
            onClick={() => setReportOpen(false)}
            className="min-h-10 rounded-lg border border-[var(--surface-border)] bg-[var(--surface-card)] px-3 py-2 text-sm font-medium"
          >
            Tutup
          </button>
        </div>
      )}
    </div>
  );
}

export function AnswerCard({ response, turnNumber }: AnswerCardProps) {
  const fallbackId = useId();
  const turnId = turnNumber ? `jawaban-${turnNumber}` : fallbackId;
  const mode = resolveAnswerMode(response);
  const evidence = describeEvidence(response);
  const isGeneral = mode === "general_explanation";
  const isAbstained = mode === "abstained";
  const needsEscalation =
    response.requires_scholar_escalation || response.question_type === "high_stakes";
  const citations = response.citations ?? [];
  const claims = response.claims ?? [];
  const citationIndexById = new Map(citations.map((c, i) => [c.passage_id, i + 1]));
  const madhhabsInCitations = new Set(citations.map((c) => c.madhhab || "unknown"));
  const groupByMadhhab =
    (response.ikhtilaf_detected || response.include_all_madhhabs) && madhhabsInCitations.size > 1;
  // Only render the main answer RTL when it is actually written in Arabic script.
  const answerIsArabic =
    !!response.answer_indonesian &&
    containsArabicScript(response.answer_indonesian) &&
    !/[a-z]/i.test(response.answer_indonesian);

  return (
    <article
      data-testid={turnNumber ? `answer-turn-${turnNumber}` : "answer-card"}
      data-answer-mode={mode}
      aria-label={turnNumber ? `Jawaban ke-${turnNumber}` : "Jawaban Ky.ai"}
      className={`space-y-4 rounded-2xl p-4 shadow-xs sm:p-5 ${
        isGeneral
          ? "border-2 border-dashed border-sky-400 bg-sky-50/40"
          : "border border-[var(--surface-border)] bg-[var(--surface-card)]"
      }`}
    >
      {/* 1. Evidence status first */}
      <div
        data-testid="answer-status-badge"
        data-evidence-level={evidence.level}
        className={`flex items-start gap-2 rounded-xl border px-3 py-2.5 text-base font-semibold ${evidence.className}`}
      >
        <span aria-hidden="true">{evidence.emoji}</span>
        <span>{evidence.text}</span>
      </div>

      {isGeneral && (
        <div
          role="note"
          data-testid="general-explanation-notice"
          className="rounded-xl border border-sky-300 bg-[var(--surface-card)] p-3 text-sm leading-relaxed text-sky-950"
        >
          <p className="font-semibold">Ini penjelasan umum dari AI.</p>
          <p className="mt-1">
            Bukan kutipan kitab dan bukan fatwa. Jangan dijadikan dasar hukum. Untuk hukum suatu
            perkara, carilah jawaban dari kitab atau tanyakan kepada kyai/ustadz.
          </p>
        </div>
      )}

      {/* 2. High-stakes escalation */}
      {needsEscalation && (
        <div
          role="note"
          data-testid="scholar-escalation-banner"
          className="rounded-xl border-2 border-amber-400 bg-amber-50 p-4 text-sm text-amber-950"
        >
          <p className="font-semibold">
            <span aria-hidden="true">⚠️ </span>
            {DEFAULT_ESCALATION_TITLE}
          </p>
          {response.escalation_notice && (
            <p className="mt-1 leading-relaxed">{response.escalation_notice}</p>
          )}
        </div>
      )}

      {/* 3. Summary / abstention */}
      {isAbstained ? (
        <div
          data-testid="abstention-body"
          className="rounded-xl border border-stone-300 bg-stone-50 p-4 text-base text-[var(--ink-primary)]"
        >
          <p className="font-semibold">Belum ditemukan rujukan yang cukup</p>
          <p className="mt-1.5 leading-relaxed">
            {response.abstention_reason ||
              "Ky.ai belum menemukan kutipan kitab yang cukup untuk menjawab pertanyaan ini. Ky.ai memilih tidak menebak."}
          </p>
          <p className="mt-2 text-sm text-[var(--ink-secondary)]">
            Silakan tanyakan kepada kyai/ustadz setempat, atau coba tulis pertanyaan dengan kata
            lain.
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {response.answer_indonesian && (
            <section aria-label={isGeneral ? "Penjelasan umum" : "Ringkasan"} className="space-y-1.5">
              <h3 className="text-sm font-semibold text-[var(--accent-primary)]">
                {isGeneral ? "Penjelasan umum (disusun AI, tanpa kutipan kitab)" : "Ringkasan (disusun AI dari rujukan di bawah)"}
              </h3>
              <p
                dir={answerIsArabic ? "rtl" : undefined}
                lang={answerIsArabic ? "ar" : undefined}
                className={`whitespace-pre-line leading-relaxed text-[var(--ink-primary)] ${
                  answerIsArabic ? "font-arabic arabic-text text-right" : "text-base"
                }`}
              >
                {response.answer_indonesian}
              </p>
            </section>
          )}

          {response.answer_arabic && (
            <section
              aria-label="Ringkasan bahasa Arab"
              className="rounded-xl border border-[var(--surface-border)] bg-[var(--surface-paper)] p-4"
            >
              <h3 className="mb-1 text-sm font-semibold text-[var(--ink-secondary)]">
                Ringkasan dalam bahasa Arab
              </h3>
              <p
                dir="rtl"
                lang="ar"
                data-testid="answer-arabic"
                className="font-arabic arabic-text text-right text-[var(--ink-primary)]"
              >
                {response.answer_arabic}
              </p>
            </section>
          )}

          {claims.length > 0 && (
            <ul className="space-y-1.5" aria-label="Poin-poin jawaban">
              {claims.map((claim, idx) => {
                const refs = claim.cited_passage_ids
                  .map((id) => citationIndexById.get(id))
                  .filter((n): n is number => typeof n === "number");
                return (
                  <li
                    key={`${idx}-${claim.statement.slice(0, 20)}`}
                    className="rounded-lg bg-[var(--surface-bg)] px-3 py-2 text-base text-[var(--ink-primary)]"
                  >
                    {claim.statement}
                    {refs.length > 0 && (
                      <span className="ml-1 text-sm font-semibold text-[var(--accent-primary)]">
                        {refs.map((n) => `[${n}]`).join("")}
                      </span>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      )}

      {/* 4. Citations */}
      {citations.length > 0 && (
        <section
          aria-label="Rujukan kitab"
          className="space-y-3 border-t border-[var(--surface-border)] pt-4"
        >
          <h3 className="text-base font-semibold text-[var(--ink-primary)]">
            <span aria-hidden="true">📖 </span>Rujukan Kitab ({citations.length})
          </h3>
          {groupByMadhhab ? (
            <div className="space-y-4" data-testid="ikhtilaf-groups">
              {groupCitationsByMadhhab(citations).map(([madhhab, items]) => (
                <div key={madhhab} className="space-y-2" data-testid={`madhhab-group-${madhhab}`}>
                  <h4 className="text-sm font-semibold text-[var(--accent-primary)]">
                    {madhhab === "unknown" ? "Madzhab tidak disebut" : `Madzhab ${formatMadhhabLabel(madhhab)}`}
                  </h4>
                  {items.map(({ citation, index }) => (
                    <CitationItem key={citation.passage_id} citation={citation} index={index} />
                  ))}
                </div>
              ))}
            </div>
          ) : (
            <div className="space-y-3">
              {citations.map((citation, index) => (
                <CitationItem key={citation.passage_id} citation={citation} index={index} />
              ))}
            </div>
          )}
        </section>
      )}

      {/* 4b. Kitab opened just now from Maktabah Syamilah */}
      {response.live_lookup?.shamela_pages_added ? (
        <p
          data-testid="live-lookup-note"
          className="rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-900"
        >
          Untuk pertanyaan ini Ky.ai baru saja membuka {response.live_lookup.shamela_pages_added} halaman
          kitab dari Maktabah Syamilah. Halaman itu lolos pemeriksaan otomatis, tetapi belum diperiksa ulama.
        </p>
      ) : null}

      {/* 4c. Related bahtsul masail discussions (pointers only) */}
      {(response.related_discussions ?? []).length > 0 && (
        <section
          data-testid="related-discussions"
          aria-label="Pembahasan terkait di PISS-KTB"
          className="space-y-2 border-t border-[var(--surface-border)] pt-4"
        >
          <h3 className="text-base font-semibold text-[var(--ink-primary)]">
            Pembahasan terkait di PISS-KTB
          </h3>
          <p className="text-sm text-[var(--ink-secondary)]">
            Tanya-jawab dan kesimpulan bahtsul masail dari komunitas PISS-KTB. Ky.ai hanya
            menautkan; baca pembahasan lengkapnya di situs aslinya.
          </p>
          <ul className="space-y-2">
            {(response.related_discussions ?? []).map((item) => (
              <li key={item.url}>
                <a
                  href={item.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="block rounded-xl border border-[var(--surface-border)] bg-[var(--surface-paper)] p-3 transition-colors hover:border-[var(--gold)]"
                >
                  <span className="block text-sm font-semibold text-[var(--ink-primary)]">
                    {item.title}
                    <span className="sr-only"> (membuka situs PISS-KTB di tab baru)</span>
                  </span>
                  <span className="mt-1 block text-xs text-[var(--ink-secondary)]">
                    piss-ktb.com
                    {item.published_at ? ` · ${new Date(item.published_at).getFullYear()}` : ""}
                    {item.labels.length ? ` · ${item.labels.join(", ")}` : ""}
                  </span>
                  {item.cited_kitab.length > 0 && (
                    <span className="mt-1 block text-xs text-[var(--gold)]">
                      Merujuk: {item.cited_kitab.join(", ")}
                    </span>
                  )}
                </a>
              </li>
            ))}
          </ul>
        </section>
      )}

      {/* 5. Ikhtilaf */}
      {!isAbstained && citations.length > 0 && (
        <p
          data-testid="ikhtilaf-notice"
          className="rounded-xl bg-[var(--surface-bg)] px-3 py-2 text-sm text-[var(--ink-primary)]"
        >
          <span aria-hidden="true">⚖️ </span>
          <strong>Ada perbedaan pendapat?</strong>{" "}
          {response.ikhtilaf_detected
            ? `Ya. Pendapat tiap madzhab ditampilkan terpisah (${(response.madhhabs_represented ?? [])
                .map((m) => formatMadhhabLabel(m))
                .join(", ")}).`
            : "Tidak ditemukan dalam rujukan di atas."}
        </p>
      )}

      {/* 6. General context (never a ruling) */}
      {response.general_context && response.general_context !== response.answer_indonesian && (
        <section
          data-testid="general-context"
          aria-label="Penjelasan umum (bukan hukum)"
          className="rounded-xl border border-dashed border-sky-300 bg-sky-50/60 p-3"
        >
          <h3 className="text-sm font-semibold text-sky-900">
            <span aria-hidden="true">🔵 </span>Penjelasan umum (bukan hukum)
          </h3>
          <p className="mt-1 whitespace-pre-line text-base leading-relaxed text-[var(--ink-primary)]">
            {response.general_context}
          </p>
        </section>
      )}

      {/* 7. Disclaimer */}
      <p className="text-sm leading-relaxed text-[var(--ink-secondary)]">
        <span aria-hidden="true">⚠️ </span>
        {response.disclaimer || "Ini informasi, bukan fatwa."}
      </p>

      {/* 8. Feedback */}
      <FeedbackBar turnId={turnId} />

      {/* 9. Details */}
      <details data-testid="answer-details" className="text-sm text-[var(--ink-secondary)]">
        <summary className="cursor-pointer select-none py-1 font-medium text-[var(--ink-primary)]">
          <span aria-hidden="true">ℹ️ </span>Detail
        </summary>
        <dl className="mt-2 grid gap-x-4 gap-y-1.5 sm:grid-cols-[auto_1fr]">
          {response.standalone_question && (
            <>
              <dt>Pertanyaan yang dipahami Ky.ai</dt>
              <dd className="text-[var(--ink-primary)]">{response.standalone_question}</dd>
            </>
          )}
          <dt>Cakupan madzhab</dt>
          <dd className="text-[var(--ink-primary)]">
            {formatMadhhabLabel(response.include_all_madhhabs ? "all" : response.madhhab_filter)}
          </dd>
          {response.model_info ? (
            <>
              <dt>Model AI</dt>
              <dd className="text-[var(--ink-primary)]">{response.model_info.answer_model}</dd>
              <dt>Versi instruksi</dt>
              <dd className="text-[var(--ink-primary)]">{response.model_info.prompt_version}</dd>
              <dt>Dari simpanan</dt>
              <dd className="text-[var(--ink-primary)]">{response.model_info.cached ? "Ya" : "Tidak"}</dd>
            </>
          ) : (
            <>
              <dt>Model AI</dt>
              <dd>Belum tersedia dari server</dd>
            </>
          )}
        </dl>
      </details>
    </article>
  );
}
