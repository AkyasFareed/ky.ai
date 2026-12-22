"use client";

import { useState, type FormEvent } from "react";

import { EvidenceResultCard } from "@/components/search/EvidenceResultCard";
import { appConfig } from "@/lib/config";
import {
  LANGUAGE_PREFERENCE_OPTIONS,
  MADHHAB_FILTER_OPTIONS,
  containsArabicScript,
  formatMadhhabLabel,
  searchEvidence,
  type LanguagePreference,
  type RetrievalMadhhabFilter,
  type RetrievalSearchResponse,
} from "@/lib/retrieval";

interface SearchPanelProps {
  defaultMadhhab?: RetrievalMadhhabFilter;
  apiBaseUrl?: string;
}

export function SearchPanel({
  defaultMadhhab = appConfig.defaultMadhhab,
  apiBaseUrl = appConfig.apiBaseUrl,
}: SearchPanelProps) {
  const [query, setQuery] = useState("");
  const [madhhab, setMadhhab] = useState<RetrievalMadhhabFilter>(defaultMadhhab);
  const [languagePreference, setLanguagePreference] = useState<LanguagePreference>("auto");
  const [loading, setLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [response, setResponse] = useState<RetrievalSearchResponse | null>(null);

  const isInputRtl = languagePreference === "ar" || containsArabicScript(query);

  async function executeSearch(
    targetQuery: string,
    targetMadhhab: RetrievalMadhhabFilter,
    targetLanguage: LanguagePreference,
  ) {
    const trimmed = targetQuery.trim();
    if (!trimmed) {
      return;
    }

    setLoading(true);
    setErrorMessage(null);

    try {
      const data = await searchEvidence(
        {
          query: trimmed,
          madhhab: targetMadhhab,
          include_all_madhhabs: targetMadhhab === "all",
          language_preference: targetLanguage,
        },
        apiBaseUrl,
      );
      setResponse(data);
    } catch (err) {
      setResponse(null);
      setErrorMessage(
        err instanceof Error
          ? err.message
          : "Unable to reach the retrieval service. Please try again.",
      );
    } finally {
      setLoading(false);
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void executeSearch(query, madhhab, languagePreference);
  }

  function handleBroadenToAllMadhhabs() {
    setMadhhab("all");
    void executeSearch(query, "all", languagePreference);
  }

  const hasInsufficientEvidence =
    response !== null &&
    (response.evidence_status === "insufficient_evidence" || response.results.length === 0);

  return (
    <div className="space-y-6">
      <form
        onSubmit={handleSubmit}
        aria-label="Verified evidence search"
        className="rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-5 shadow-xs"
      >
        <div className="space-y-4">
          <div>
            <label
              htmlFor="evidence-search-input"
              className="block text-xs font-semibold uppercase tracking-wider text-[var(--accent-primary)]"
            >
              Search Query (Indonesian or Arabic)
            </label>
            <div className="mt-2 flex flex-col gap-3 sm:flex-row">
              <input
                id="evidence-search-input"
                type="search"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                dir={isInputRtl ? "rtl" : "ltr"}
                lang={isInputRtl ? "ar" : undefined}
                placeholder='Contoh: syarat sah wudhu atau "الوضوء" ...'
                className={`w-full flex-1 rounded-lg border border-[var(--surface-border)] bg-[var(--surface-paper)] px-3.5 py-2.5 text-sm text-[var(--ink-primary)] placeholder:text-[var(--ink-secondary)]/70 focus:border-[var(--accent-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-primary)]/20 ${
                  isInputRtl ? "font-arabic text-right text-base" : ""
                }`}
              />
              <button
                type="submit"
                disabled={loading || query.trim().length === 0}
                className="inline-flex items-center justify-center rounded-lg bg-[var(--accent-primary)] px-5 py-2.5 text-sm font-semibold text-white transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {loading ? "Searching..." : "Search Evidence"}
              </button>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label
                htmlFor="madhhab-filter-select"
                className="block text-xs font-medium text-[var(--ink-secondary)]"
              >
                Madhhab Scope
              </label>
              <select
                id="madhhab-filter-select"
                value={madhhab}
                onChange={(event) => setMadhhab(event.target.value as RetrievalMadhhabFilter)}
                className="mt-1.5 w-full rounded-lg border border-[var(--surface-border)] bg-[var(--surface-bg)] px-3 py-2 text-sm font-medium text-[var(--ink-primary)] focus:border-[var(--accent-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-primary)]/20"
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
                htmlFor="language-preference-select"
                className="block text-xs font-medium text-[var(--ink-secondary)]"
              >
                Language Preference
              </label>
              <select
                id="language-preference-select"
                value={languagePreference}
                onChange={(event) =>
                  setLanguagePreference(event.target.value as LanguagePreference)
                }
                className="mt-1.5 w-full rounded-lg border border-[var(--surface-border)] bg-[var(--surface-bg)] px-3 py-2 text-sm font-medium text-[var(--ink-primary)] focus:border-[var(--accent-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-primary)]/20"
              >
                {LANGUAGE_PREFERENCE_OPTIONS.map((option) => (
                  <option key={option.id} value={option.id}>
                    {option.label}
                  </option>
                ))}
              </select>
            </div>
          </div>
        </div>
      </form>

      {/* Loading State */}
      {loading && (
        <div
          role="status"
          aria-live="polite"
          className="rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-6 text-sm text-[var(--ink-secondary)]"
        >
          Searching verified corpus passages&hellip;
        </div>
      )}

      {/* Error State */}
      {!loading && errorMessage && (
        <div
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50/70 p-5 text-sm text-red-900"
        >
          <p className="font-semibold">Unable to complete evidence search</p>
          <p className="mt-1 text-xs text-red-800">{errorMessage}</p>
          <button
            type="button"
            onClick={() => void executeSearch(query, madhhab, languagePreference)}
            className="mt-3 rounded-lg border border-red-300 bg-white px-3 py-1.5 text-xs font-medium text-red-900 transition-colors hover:bg-red-50"
          >
            Try Again
          </button>
        </div>
      )}

      {/* Initial Idle State */}
      {!loading && !errorMessage && response === null && (
        <div className="rounded-xl border border-dashed border-[var(--surface-border)] bg-[var(--surface-paper)] p-6 text-sm text-[var(--ink-secondary)]">
          <p className="font-medium text-[var(--ink-primary)]">
            Direct retrieval from curated, reference-traceable passages
          </p>
          <p className="mt-1 leading-relaxed">
            Enter an Indonesian or Arabic query to retrieve ranked passages with full bibliographic
            provenance and verification status. Shafi&apos;i is selected by default; switch to
            another school or All Madhhabs to compare sources explicitly.
          </p>
        </div>
      )}

      {/* Honest No-Evidence / Abstention State */}
      {!loading && !errorMessage && response !== null && hasInsufficientEvidence && (
        <section
          role="status"
          data-testid="no-evidence-state"
          className="rounded-xl border border-amber-300/70 bg-amber-50/60 p-6"
        >
          <p className="text-xs font-semibold uppercase tracking-wider text-amber-900">
            Insufficient Verified Evidence
          </p>
          <p className="mt-2 text-sm leading-relaxed text-[var(--ink-primary)]">
            {response.no_evidence_message ||
              "No sufficiently relevant verified passages were found for this query in the current madhhab scope."}
          </p>
          <p className="mt-2 text-xs text-[var(--ink-secondary)]">
            Scope: {formatMadhhabLabel(response.include_all_madhhabs ? "all" : response.madhhab_filter)}
            {" · "}
            Detected language: {response.query.detected_language}
          </p>
          {!response.include_all_madhhabs && madhhab !== "all" && (
            <button
              type="button"
              onClick={handleBroadenToAllMadhhabs}
              className="mt-4 rounded-lg border border-[var(--accent-primary)] bg-white px-3.5 py-2 text-xs font-semibold text-[var(--accent-primary)] transition-colors hover:bg-[var(--accent-subtle)]"
            >
              Search Across All Madhhabs
            </button>
          )}
        </section>
      )}

      {/* Ranked Evidence Results */}
      {!loading && !errorMessage && response !== null && !hasInsufficientEvidence && (
        <section aria-label="Search results" className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[var(--ink-secondary)]">
            <p>
              Showing <strong className="text-[var(--ink-primary)]">{response.total_returned}</strong>{" "}
              verified {response.total_returned === 1 ? "passage" : "passages"} · Scope:{" "}
              <strong className="text-[var(--ink-primary)]">
                {formatMadhhabLabel(
                  response.include_all_madhhabs ? "all" : response.madhhab_filter,
                )}
              </strong>
            </p>
            <p>
              Detected language: {response.query.detected_language}
              {response.query.is_exact_phrase ? " · Exact phrase" : ""}
            </p>
          </div>

          {response.evidence_status === "low_confidence" && (
            <div
              role="note"
              data-testid="low-confidence-banner"
              className="rounded-xl border border-amber-300/70 bg-amber-50/60 px-4 py-3 text-xs text-amber-950"
            >
              Retrieved passages have limited confidence for this query. Inspect the full context
              and scanned source via Living References before relying on an excerpt.
            </div>
          )}

          <div className="space-y-4">
            {response.results.map((item, index) => (
              <EvidenceResultCard key={item.passage_id} result={item} rank={index + 1} />
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
