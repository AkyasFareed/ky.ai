import type { Metadata } from "next";

import { AskPanel } from "@/components/chat/AskPanel";
import { appConfig } from "@/lib/config";

export const metadata: Metadata = {
  title: `Ask Ky.ai — ${appConfig.appName}`,
  description:
    "Ask Indonesian or Arabic questions grounded strictly in verified Islamic sources with Living References and honest abstention.",
};

export default function AskPage() {
  return (
    <div className="space-y-6">
      <section className="space-y-2">
        <p className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-primary)]">
          Grounded AI Answer Engine
        </p>
        <h1 className="text-2xl font-bold tracking-tight text-[var(--ink-primary)] sm:text-3xl">
          Ask Ky.ai
        </h1>
        <p className="max-w-2xl text-sm leading-relaxed text-[var(--ink-secondary)]">
          Retrieval-first Q&amp;A grounded strictly in verified passages with DB-sourced citations
          and direct links to Living References. When verified evidence is insufficient, Ky.ai
          abstains transparently.
        </p>
      </section>

      <AskPanel />
    </div>
  );
}
