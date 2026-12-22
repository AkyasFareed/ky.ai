import type { Metadata } from "next";

import { appConfig } from "@/lib/config";

export const metadata: Metadata = {
  title: `Privacy Policy — ${appConfig.appName}`,
  description:
    "Public Beta Privacy Policy describing data minimization, query processing, third-party AI API disclosures, and reviewer audit logs.",
};

export default function PrivacyPage() {
  return (
    <article className="mx-auto max-w-3xl space-y-6 rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-6 sm:p-8">
      <header className="space-y-2 border-b border-[var(--surface-border)] pb-4">
        <p className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-primary)]">
          Public Beta Legal Notice
        </p>
        <h1 className="text-2xl font-bold tracking-tight text-[var(--ink-primary)]">
          Privacy Policy
        </h1>
        <p className="text-xs text-[var(--ink-secondary)]">
          Applies to the {appConfig.appName} Public Beta web application and API.
        </p>
      </header>

      <section className="space-y-2 text-sm leading-relaxed text-[var(--ink-secondary)]">
        <h2 className="text-base font-semibold text-[var(--ink-primary)]">
          1. Data Minimization &amp; No Account Requirement
        </h2>
        <p>
          Public users can search verified passages, inspect Living References, and ask questions
          without creating an account or submitting personal identification data. Please avoid
          entering sensitive personal, medical, financial, or private family details in your search
          or question queries.
        </p>
      </section>

      <section className="space-y-2 text-sm leading-relaxed text-[var(--ink-secondary)]">
        <h2 className="text-base font-semibold text-[var(--ink-primary)]">
          2. Query Handling &amp; Third-Party AI Processing (Google Gemini API)
        </h2>
        <p>
          When you submit a query to Evidence Search (semantic retrieval) or Ask Ky.ai, your query
          text and retrieved verified source excerpts are transmitted to the Google Gemini API
          (Gemini Embedding and Gemini 2.5 Flash) solely to compute embeddings and synthesize a
          citation-grounded response. Requests are processed over encrypted HTTPS connections.
        </p>
      </section>

      <section className="space-y-2 text-sm leading-relaxed text-[var(--ink-secondary)]">
        <h2 className="text-base font-semibold text-[var(--ink-primary)]">
          3. Operational Logs &amp; Reviewer Audit Trails
        </h2>
        <p>
          The backend records minimal technical telemetry (HTTP status counts, latency metrics, and
          rate-limiting counters) to protect service stability. Administrative and scholarly
          reviewer actions (staging, verification gate updates, approval/rejection decisions, and
          controlled imports) are recorded in an immutable internal audit log for accountability.
        </p>
      </section>

      <section className="space-y-2 text-sm leading-relaxed text-[var(--ink-secondary)]">
        <h2 className="text-base font-semibold text-[var(--ink-primary)]">
          4. Public Beta Notice
        </h2>
        <p>
          During Public Beta, corpus coverage is actively expanding and operational policies may be
          updated as the platform matures toward full production release.
        </p>
      </section>
    </article>
  );
}
