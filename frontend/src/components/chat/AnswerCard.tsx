"use client";

import Link from "next/link";
import { useState } from "react";

import type { AnswerCitation, AskQuestionResponse } from "@/lib/answers";
import { formatMadhhabLabel } from "@/lib/retrieval";

interface AnswerCardProps {
  response: AskQuestionResponse;
  turnNumber?: number;
}

function statusBadgeStyle(status: AskQuestionResponse["status"]): string {
  switch (status) {
    case "answered":
      return "bg-[var(--accent-subtle)] text-[var(--accent-primary)]";
    case "low_confidence":
      return "bg-amber-100 text-amber-900";
    case "abstained":
      return "bg-stone-200 text-stone-800";
  }
}

function statusLabel(status: AskQuestionResponse["status"]): string {
  switch (status) {
    case "answered":
      return "Grounded Answer";
    case "low_confidence":
      return "Low Confidence";
    case "abstained":
      return "Abstained";
  }
}

function CitationItem({ citation, index }: { citation: AnswerCitation; index: number }) {
  const [expanded, setExpanded] = useState(false);
  const referenceHref = citation.living_reference_path || `/references/${citation.passage_id}`;
  const hasVerifiedTranslation = Boolean(
    citation.translation_verified && citation.indonesian_translation,
  );

  return (
    <article
      data-testid={`citation-card-${citation.passage_id}`}
      className="rounded-xl border border-[var(--surface-border)] bg-[var(--surface-bg)] p-4"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded bg-[var(--surface-card)] px-1.5 py-0.5 text-[11px] font-semibold text-[var(--ink-primary)]">
              [{index + 1}]
            </span>
            <span className="rounded-full bg-[var(--accent-subtle)] px-2.5 py-0.5 text-[11px] font-medium text-[var(--accent-primary)]">
              {formatMadhhabLabel(citation.madhhab)}
            </span>
            {citation.book_title_latin && (
              <span className="text-xs font-semibold text-[var(--ink-primary)]">
                {citation.book_title_latin}
              </span>
            )}
          </div>

          {citation.book_title_arabic && (
            <p
              dir="rtl"
              lang="ar"
              className="font-arabic text-right text-sm text-[var(--ink-primary)]"
            >
              {citation.book_title_arabic}
            </p>
          )}

          <p className="text-[11px] text-[var(--ink-secondary)]">
            {[
              citation.source_name,
              citation.edition_identifier ? `Edition: ${citation.edition_identifier}` : null,
              citation.volume_number !== null ? `Vol. ${citation.volume_number}` : null,
              citation.printed_page_labels.length > 0
                ? `p. ${citation.printed_page_labels.join(", ")}`
                : null,
              citation.locator_value ? `Locator: ${citation.locator_value}` : null,
            ]
              .filter(Boolean)
              .join(" · ")}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            aria-expanded={expanded}
            onClick={() => setExpanded((prev) => !prev)}
            className="rounded-lg border border-[var(--surface-border)] bg-[var(--surface-card)] px-2.5 py-1.5 text-xs font-medium text-[var(--ink-primary)] transition-colors hover:bg-[var(--surface-subtle)]"
          >
            {expanded ? "Hide Verbatim Arabic" : "Show Verbatim Arabic"}
          </button>

          <Link
            href={referenceHref}
            className="inline-flex items-center gap-1 rounded-lg bg-[var(--accent-primary)] px-3 py-1.5 text-xs font-semibold text-white transition-opacity hover:opacity-90"
          >
            Open Living Reference
            <span aria-hidden="true">&rarr;</span>
          </Link>
        </div>
      </div>

      {expanded && (
        <div
          data-testid={`citation-expanded-${citation.passage_id}`}
          className="mt-3 space-y-3 border-t border-[var(--surface-border)] pt-3"
        >
          <div className="rounded-lg border border-[var(--surface-border)] bg-[var(--surface-paper)] p-3.5">
            <p
              dir="rtl"
              lang="ar"
              data-testid={`citation-arabic-${citation.passage_id}`}
              className="font-arabic text-right text-xl text-[var(--ink-primary)]"
            >
              {citation.original_arabic_text}
            </p>
          </div>

          <div className="text-xs">
            {hasVerifiedTranslation ? (
              <>
                <p className="font-semibold uppercase tracking-wide text-[var(--accent-primary)]">
                  Verified Indonesian Translation
                </p>
                <p className="mt-1 text-sm leading-relaxed text-[var(--ink-primary)]">
                  {citation.indonesian_translation}
                </p>
              </>
            ) : (
              <p className="italic text-[var(--ink-secondary)]">
                Verified translation unavailable
              </p>
            )}
          </div>
        </div>
      )}
    </article>
  );
}

export function AnswerCard({ response, turnNumber }: AnswerCardProps) {
  const scopeLabel = formatMadhhabLabel(
    response.include_all_madhhabs ? "all" : response.madhhab_filter,
  );

  return (
    <article
      data-testid={turnNumber ? `answer-turn-${turnNumber}` : "answer-card"}
      className="space-y-4 rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-5 shadow-xs"
    >
      {/* Question & Status Header */}
      <div className="border-b border-[var(--surface-border)] pb-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            {typeof turnNumber === "number" && (
              <span className="rounded bg-[var(--surface-subtle)] px-2 py-0.5 text-[11px] font-semibold text-[var(--ink-secondary)]">
                Turn {turnNumber}
              </span>
            )}
            <span
              data-testid="answer-status-badge"
              className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${statusBadgeStyle(response.status)}`}
            >
              {statusLabel(response.status)}
            </span>
            <span className="rounded-full bg-[var(--surface-subtle)] px-2.5 py-0.5 text-xs text-[var(--ink-secondary)]">
              Confidence: {response.confidence_level}
            </span>
            <span className="rounded-full bg-[var(--surface-subtle)] px-2.5 py-0.5 text-xs text-[var(--ink-secondary)]">
              Scope: {scopeLabel}
            </span>
          </div>

          {response.status !== "abstained" && (
            <span className="font-mono text-xs text-[var(--ink-secondary)]">
              Citation coverage: {Math.round(response.citation_coverage * 100)}%
            </span>
          )}
        </div>

        <h2 className="mt-2.5 text-base font-semibold text-[var(--ink-primary)]">
          {response.question}
        </h2>
      </div>

      {/* High-Stakes Scholar Escalation Banner */}
      {response.requires_scholar_escalation && (
        <div
          role="note"
          data-testid="scholar-escalation-banner"
          className="rounded-xl border border-amber-400/70 bg-amber-50 p-4 text-xs text-amber-950"
        >
          <p className="font-semibold uppercase tracking-wide text-amber-900">
            Qualified Scholar Consultation Recommended
          </p>
          <p className="mt-1 leading-relaxed">
            {response.escalation_notice ||
              "This topic involves sensitive personal, family, legal, or crisis rulings. Please consult a qualified scholar (ustadz/mufti) or official religious authority directly."}
          </p>
        </div>
      )}

      {/* Ikhtilaf Notice */}
      {response.ikhtilaf_detected && (
        <div
          data-testid="ikhtilaf-notice"
          className="rounded-xl border border-[var(--accent-primary)]/30 bg-[var(--accent-subtle)]/70 px-4 py-3 text-xs text-[var(--ink-primary)]"
        >
          <span className="font-semibold text-[var(--accent-primary)]">
            Cross-Madhhab Ikhtilaf Noted:
          </span>{" "}
          Opinions from multiple schools are represented separately (
          {response.madhhabs_represented.map((m) => formatMadhhabLabel(m)).join(", ")}).
        </div>
      )}

      {/* Main Answer or Abstention Body */}
      {response.status === "abstained" ? (
        <div
          data-testid="abstention-body"
          className="rounded-xl border border-stone-300 bg-stone-50 p-4 text-sm text-[var(--ink-primary)]"
        >
          <p className="text-xs font-semibold uppercase tracking-wider text-stone-700">
            Insufficient Verified Evidence — Abstaining
          </p>
          <p className="mt-1.5 leading-relaxed">
            {response.abstention_reason ||
              "No sufficiently verified passages were found in the current corpus to answer this question reliably."}
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {response.answer_indonesian && (
            <div className="space-y-1.5">
              <p className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-primary)]">
                Grounded Explanation (Indonesian)
              </p>
              <p className="whitespace-pre-line text-sm leading-relaxed text-[var(--ink-primary)]">
                {response.answer_indonesian}
              </p>
            </div>
          )}

          {response.answer_arabic && (
            <div className="rounded-xl border border-[var(--surface-border)] bg-[var(--surface-paper)] p-4">
              <p className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-secondary)]">
                Arabic Summary
              </p>
              <p
                dir="rtl"
                lang="ar"
                className="font-arabic text-right text-lg text-[var(--ink-primary)]"
              >
                {response.answer_arabic}
              </p>
            </div>
          )}

          {response.claims.length > 0 && (
            <div className="space-y-2 border-t border-[var(--surface-border)] pt-3">
              <p className="text-xs font-semibold uppercase tracking-wider text-[var(--ink-secondary)]">
                Verified Claims Breakdown
              </p>
              <ul className="space-y-1.5">
                {response.claims.map((claim, idx) => (
                  <li
                    key={`${idx}-${claim.statement.slice(0, 20)}`}
                    className="flex flex-wrap items-baseline justify-between gap-2 rounded-lg bg-[var(--surface-bg)] px-3 py-2 text-xs"
                  >
                    <span className="text-[var(--ink-primary)]">{claim.statement}</span>
                    <span className="text-[11px] text-[var(--ink-secondary)]">
                      {claim.madhhab ? `${formatMadhhabLabel(claim.madhhab)} · ` : ""}
                      {claim.cited_passage_ids.length}{" "}
                      {claim.cited_passage_ids.length === 1 ? "source" : "sources"}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      {/* Grounded Citations */}
      {response.citations.length > 0 && (
        <section aria-label="Cited verified sources" className="space-y-3 border-t border-[var(--surface-border)] pt-4">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-primary)]">
            Verified Citations ({response.citations.length})
          </h3>
          <div className="space-y-3">
            {response.citations.map((citation, index) => (
              <CitationItem key={citation.passage_id} citation={citation} index={index} />
            ))}
          </div>
        </section>
      )}

      {/* Non-Mufti Disclaimer Footer */}
      <p className="border-t border-[var(--surface-border)] pt-3 text-[11px] leading-relaxed text-[var(--ink-secondary)]">
        {response.disclaimer}
      </p>
    </article>
  );
}
