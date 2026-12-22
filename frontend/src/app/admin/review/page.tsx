import type { Metadata } from "next";

import { ReviewerDashboard } from "@/components/review/ReviewerDashboard";
import { appConfig } from "@/lib/config";

export const metadata: Metadata = {
  title: `Reviewer Queue — ${appConfig.appName}`,
  description:
    "Administrative curation and scholarly review dashboard for staged passages, verification gates, and controlled import.",
};

export default function AdminReviewPage() {
  return (
    <div className="space-y-6">
      <section className="space-y-2">
        <p className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-primary)]">
          Knowledge Ingestion &amp; Curation
        </p>
        <h1 className="text-2xl font-bold tracking-tight text-[var(--ink-primary)] sm:text-3xl">
          Reviewer Queue
        </h1>
        <p className="max-w-2xl text-sm leading-relaxed text-[var(--ink-secondary)]">
          Inspect staged records, verify all five independent scholarly and licensing gates, record
          approval or correction decisions, and trigger controlled transactional imports into the
          public knowledge base.
        </p>
      </section>

      <ReviewerDashboard />
    </div>
  );
}
