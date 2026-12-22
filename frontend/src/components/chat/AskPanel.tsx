"use client";

import { useState, type FormEvent } from "react";

import { AnswerCard } from "@/components/chat/AnswerCard";
import { askGroundedQuestion, type AskQuestionResponse } from "@/lib/answers";
import { appConfig } from "@/lib/config";
import {
  LANGUAGE_PREFERENCE_OPTIONS,
  MADHHAB_FILTER_OPTIONS,
  containsArabicScript,
  type LanguagePreference,
  type RetrievalMadhhabFilter,
} from "@/lib/retrieval";

interface ConversationTurn {
  id: string;
  response: AskQuestionResponse;
}

interface AskPanelProps {
  defaultMadhhab?: RetrievalMadhhabFilter;
  apiBaseUrl?: string;
}

export function AskPanel({
  defaultMadhhab = appConfig.defaultMadhhab,
  apiBaseUrl = appConfig.apiBaseUrl,
}: AskPanelProps) {
  const [question, setQuestion] = useState("");
  const [madhhab, setMadhhab] = useState<RetrievalMadhhabFilter>(defaultMadhhab);
  const [languagePreference, setLanguagePreference] = useState<LanguagePreference>("auto");
  const [turns, setTurns] = useState<ConversationTurn[]>([]);
  const [loading, setLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const isInputRtl = languagePreference === "ar" || containsArabicScript(question);

  async function submitQuestion(text: string) {
    const trimmed = text.trim();
    if (!trimmed) return;

    setLoading(true);
    setErrorMessage(null);

    try {
      const response = await askGroundedQuestion(
        {
          question: trimmed,
          madhhab,
          include_all_madhhabs: madhhab === "all",
          language_preference: languagePreference,
        },
        apiBaseUrl,
      );
      setTurns((prev) => [
        ...prev,
        { id: `${Date.now()}-${prev.length + 1}`, response },
      ]);
      setQuestion("");
    } catch (err) {
      setErrorMessage(
        err instanceof Error
          ? err.message
          : "Unable to reach the grounded answer service. Please try again.",
      );
    } finally {
      setLoading(false);
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void submitQuestion(question);
  }

  return (
    <div className="space-y-6">
      {/* Question Form */}
      <form
        onSubmit={handleSubmit}
        aria-label="Ask a grounded Islamic knowledge question"
        className="rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-5 shadow-xs"
      >
        <div className="space-y-4">
          <div>
            <label
              htmlFor="ask-question-input"
              className="block text-xs font-semibold uppercase tracking-wider text-[var(--accent-primary)]"
            >
              Ask a Question (Indonesian or Arabic)
            </label>
            <textarea
              id="ask-question-input"
              rows={3}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              dir={isInputRtl ? "rtl" : "ltr"}
              lang={isInputRtl ? "ar" : undefined}
              placeholder="Contoh: Apa saja fardhu wudhu menurut mazhab Syafi'i? atau اسأل بالعربية..."
              className={`mt-2 w-full rounded-lg border border-[var(--surface-border)] bg-[var(--surface-paper)] px-3.5 py-2.5 text-sm text-[var(--ink-primary)] placeholder:text-[var(--ink-secondary)]/70 focus:border-[var(--accent-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-primary)]/20 ${
                isInputRtl ? "font-arabic text-right text-base" : ""
              }`}
            />
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label
                htmlFor="ask-madhhab-select"
                className="block text-xs font-medium text-[var(--ink-secondary)]"
              >
                Madhhab Scope
              </label>
              <select
                id="ask-madhhab-select"
                value={madhhab}
                onChange={(e) => setMadhhab(e.target.value as RetrievalMadhhabFilter)}
                className="mt-1.5 w-full rounded-lg border border-[var(--surface-border)] bg-[var(--surface-bg)] px-3 py-2 text-sm font-medium text-[var(--ink-primary)]"
              >
                {MADHHAB_FILTER_OPTIONS.map((option) => (
                  <option key={option.id} value={option.id}>
                    {option.id === appConfig.defaultMadhhab
                      ? `${option.label} (Default)`
                      : option.label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="ask-language-select"
                className="block text-xs font-medium text-[var(--ink-secondary)]"
              >
                Language Preference
              </label>
              <select
                id="ask-language-select"
                value={languagePreference}
                onChange={(e) => setLanguagePreference(e.target.value as LanguagePreference)}
                className="mt-1.5 w-full rounded-lg border border-[var(--surface-border)] bg-[var(--surface-bg)] px-3 py-2 text-sm font-medium text-[var(--ink-primary)]"
              >
                {LANGUAGE_PREFERENCE_OPTIONS.map((option) => (
                  <option key={option.id} value={option.id}>
                    {option.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
            <p className="text-[11px] text-[var(--ink-secondary)]">
              Educational reference assistant only — not a mufti or binding fatwa authority.
            </p>
            <div className="flex items-center gap-2">
              {turns.length > 0 && (
                <button
                  type="button"
                  onClick={() => setTurns([])}
                  className="rounded-lg border border-[var(--surface-border)] bg-[var(--surface-bg)] px-3 py-2 text-xs font-medium text-[var(--ink-secondary)] hover:text-[var(--ink-primary)]"
                >
                  Clear History
                </button>
              )}
              <button
                type="submit"
                disabled={loading || question.trim().length === 0}
                className="rounded-lg bg-[var(--accent-primary)] px-5 py-2.5 text-sm font-semibold text-white transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {loading ? "Retrieving & Verifying..." : "Ask Ky.ai"}
              </button>
            </div>
          </div>
        </div>
      </form>

      {/* Loading State */}
      {loading && (
        <div
          role="status"
          aria-live="polite"
          className="rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-5 text-sm text-[var(--ink-secondary)]"
        >
          Retrieving verified sources and verifying citation integrity&hellip;
        </div>
      )}

      {/* Error State */}
      {errorMessage && (
        <div
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50/70 p-5 text-sm text-red-900"
        >
          <p className="font-semibold">Unable to generate grounded answer</p>
          <p className="mt-1 text-xs text-red-800">{errorMessage}</p>
        </div>
      )}

      {/* Empty Welcome State */}
      {!loading && turns.length === 0 && !errorMessage && (
        <div className="rounded-xl border border-dashed border-[var(--surface-border)] bg-[var(--surface-paper)] p-6 text-sm text-[var(--ink-secondary)]">
          <p className="font-medium text-[var(--ink-primary)]">
            Retrieval-First Grounded Answers with Living References
          </p>
          <p className="mt-1 leading-relaxed">
            Every answer is strictly grounded in curated, verified passages from our knowledge
            base. If sufficient verified evidence is not available, Ky.ai will abstain rather than
            guess. Shafi&apos;i is selected by default; choose All Madhhabs to compare schools
            explicitly.
          </p>
        </div>
      )}

      {/* Session Conversation History */}
      {turns.length > 0 && (
        <section aria-label="Conversation history" className="space-y-5">
          {turns.map((turn, index) => (
            <AnswerCard key={turn.id} response={turn.response} turnNumber={index + 1} />
          ))}
        </section>
      )}
    </div>
  );
}
