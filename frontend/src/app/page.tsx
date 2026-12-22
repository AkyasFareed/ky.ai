import Link from "next/link";

import { SystemStatusCard } from "@/components/status/SystemStatusCard";
import { SUPPORTED_MADHHABS, appConfig } from "@/lib/config";

export default function HomePage() {
  return (
    <div className="space-y-8">
      <section className="space-y-3">
        <p className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-primary)]">
          Curated Islamic Knowledge Platform
        </p>
        <h1 className="text-3xl font-bold tracking-tight text-[var(--ink-primary)] sm:text-4xl">
          {appConfig.appName}
        </h1>
        <p className="max-w-2xl text-base leading-relaxed text-[var(--ink-secondary)]">
          A production-oriented foundation for a curated, reference-traceable Islamic knowledge
          platform built for the general public. Scholarly accuracy and verifiable citations take
          precedence over answer completion.
        </p>
        <div className="flex flex-wrap items-center gap-3 pt-2">
          <Link
            href="/ask"
            className="inline-flex items-center gap-2 rounded-lg bg-[var(--accent-primary)] px-4 py-2.5 text-sm font-semibold text-white transition-opacity hover:opacity-90"
          >
            Ask Ky.ai
            <span aria-hidden="true">&rarr;</span>
          </Link>
          <Link
            href="/search"
            className="inline-flex items-center gap-2 rounded-lg border border-[var(--surface-border)] bg-[var(--surface-card)] px-4 py-2.5 text-sm font-semibold text-[var(--ink-primary)] transition-colors hover:bg-[var(--surface-subtle)]"
          >
            Open Evidence Search
          </Link>
        </div>
      </section>

      <SystemStatusCard />

      <section
        aria-labelledby="principles-heading"
        className="grid gap-4 sm:grid-cols-2"
      >
        <h2 id="principles-heading" className="sr-only">
          Core Architectural Principles
        </h2>

        <article className="rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-5">
          <h3 className="text-sm font-semibold text-[var(--ink-primary)]">
            Madhhab Coverage
          </h3>
          <p className="mt-1 text-sm text-[var(--ink-secondary)]">
            Designed to represent all four Sunni legal schools clearly without mixing opinions.
          </p>
          <ul className="mt-3 flex flex-wrap gap-2">
            {SUPPORTED_MADHHABS.map((madhhab) => {
              const isDefault = madhhab.id === appConfig.defaultMadhhab;
              return (
                <li
                  key={madhhab.id}
                  className={`rounded-md px-2.5 py-1 text-xs font-medium ${
                    isDefault
                      ? "bg-[var(--accent-primary)] text-white"
                      : "bg-[var(--accent-subtle)] text-[var(--accent-primary)]"
                  }`}
                >
                  {madhhab.label}
                  {isDefault ? " (Default)" : ""}
                </li>
              );
            })}
          </ul>
        </article>

        <article className="rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-5">
          <h3 className="text-sm font-semibold text-[var(--ink-primary)]">
            Curated Sources &amp; Review Readiness
          </h3>
          <p className="mt-1 text-sm text-[var(--ink-secondary)]">
            No unverified religious content or AI chat responses are active in Sprint 1. The
            architecture is prepared for verified source curation, pgvector indexing, Gemini API
            orchestration, and human expert review in subsequent sprints.
          </p>
        </article>
      </section>
    </div>
  );
}
