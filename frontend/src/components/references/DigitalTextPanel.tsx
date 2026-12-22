"use client";

import { useState } from "react";

import type { PublicPassageSnippet } from "@/lib/references";

interface DigitalTextPanelProps {
  currentPassage: PublicPassageSnippet;
  previousPassages: PublicPassageSnippet[];
  nextPassages: PublicPassageSnippet[];
  activePassageId: string;
  onSelectPassage: (passageId: string) => void;
}

export function DigitalTextPanel({
  currentPassage,
  previousPassages,
  nextPassages,
  activePassageId,
  onSelectPassage,
}: DigitalTextPanelProps) {
  const [showTranslation, setShowTranslation] = useState<boolean>(false);

  const hasVerifiedTranslation = Boolean(
    currentPassage.translation_verified && currentPassage.indonesian_translation,
  );

  return (
    <section
      aria-label="Digital Arabic Text and Context"
      className="rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)]"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--surface-border)] px-5 py-3.5">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-primary)]">
          Digital Text &amp; Context
        </h2>

        <button
          type="button"
          role="switch"
          aria-checked={showTranslation}
          onClick={() => setShowTranslation((prev) => !prev)}
          className={`rounded-full border px-3 py-1 text-xs font-medium transition-colors ${
            showTranslation
              ? "border-[var(--accent-primary)] bg-[var(--accent-primary)] text-white"
              : "border-[var(--surface-border)] bg-[var(--surface-bg)] text-[var(--ink-primary)]"
          }`}
        >
          {showTranslation ? "Hide Indonesian Translation" : "Show Indonesian Translation"}
        </button>
      </div>

      <div className="space-y-5 p-5">
        {/* Context Before */}
        {previousPassages.length > 0 && (
          <div className="space-y-3 border-b border-dashed border-[var(--surface-border)] pb-4">
            <p className="text-xs font-medium text-[var(--ink-secondary)]">Context before</p>
            {previousPassages.map((item) => (
              <div
                key={item.id}
                onClick={() => onSelectPassage(item.id)}
                className="cursor-pointer rounded-lg px-3 py-2 text-[var(--ink-secondary)] transition-colors hover:bg-[var(--surface-bg)]"
              >
                <p dir="rtl" lang="ar" className="font-arabic text-right text-lg">
                  {item.original_arabic_text}
                </p>
              </div>
            ))}
          </div>
        )}

        {/* Cited Primary Passage */}
        <article
          data-testid="cited-passage-card"
          onClick={() => onSelectPassage(currentPassage.id)}
          className={`cursor-pointer rounded-xl border p-5 transition-colors ${
            activePassageId === currentPassage.id
              ? "border-amber-600/60 bg-[var(--surface-paper)] ring-1 ring-amber-600/20"
              : "border-[var(--surface-border)] bg-[var(--surface-paper)]"
          }`}
        >
          <div className="mb-3 flex items-center justify-between gap-2 text-xs text-[var(--ink-secondary)]">
            <span className="font-medium text-amber-800">Cited Passage</span>
            {currentPassage.printed_page_label && (
              <span>Printed p. {currentPassage.printed_page_label}</span>
            )}
          </div>

          <p
            dir="rtl"
            lang="ar"
            data-testid="arabic-original-text"
            className="font-arabic text-right text-2xl text-[var(--ink-primary)]"
          >
            {currentPassage.original_arabic_text}
          </p>

          {showTranslation && (
            <div
              data-testid="indonesian-translation-box"
              className="mt-4 border-t border-[var(--surface-border)] pt-4"
            >
              {hasVerifiedTranslation ? (
                <>
                  <p className="text-xs font-medium uppercase tracking-wide text-[var(--accent-primary)]">
                    Verified Indonesian Translation
                  </p>
                  <p className="mt-1.5 text-sm leading-relaxed text-[var(--ink-primary)]">
                    {currentPassage.indonesian_translation}
                  </p>
                </>
              ) : (
                <p className="text-xs italic text-[var(--ink-secondary)]">
                  Verified Indonesian translation is not yet available for this passage.
                </p>
              )}
            </div>
          )}
        </article>

        {/* Context After */}
        {nextPassages.length > 0 && (
          <div className="space-y-3 border-t border-dashed border-[var(--surface-border)] pt-4">
            <p className="text-xs font-medium text-[var(--ink-secondary)]">Context after</p>
            {nextPassages.map((item) => (
              <div
                key={item.id}
                onClick={() => onSelectPassage(item.id)}
                className="cursor-pointer rounded-lg px-3 py-2 text-[var(--ink-secondary)] transition-colors hover:bg-[var(--surface-bg)]"
              >
                <p dir="rtl" lang="ar" className="font-arabic text-right text-lg">
                  {item.original_arabic_text}
                </p>
              </div>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}
