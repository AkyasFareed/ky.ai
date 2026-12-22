import type { Metadata } from "next";

import { SearchPanel } from "@/components/search/SearchPanel";
import { appConfig } from "@/lib/config";

export const metadata: Metadata = {
  title: `Evidence Search — ${appConfig.appName}`,
  description:
    "Search curated, reference-traceable Islamic corpus passages in Indonesian and Arabic with madhhab filtering and Living References.",
};

export default function SearchPage() {
  return (
    <div className="space-y-6">
      <section className="space-y-2">
        <p className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-primary)]">
          Verified Corpus Retrieval
        </p>
        <h1 className="text-2xl font-bold tracking-tight text-[var(--ink-primary)] sm:text-3xl">
          Evidence Search
        </h1>
        <p className="max-w-2xl text-sm leading-relaxed text-[var(--ink-secondary)]">
          Retrieve ranked passages directly from curated sources with full bibliographic
          provenance, verification status, and direct links to Living References. No AI chat
          synthesis is active on this page.
        </p>
      </section>

      <SearchPanel />
    </div>
  );
}
