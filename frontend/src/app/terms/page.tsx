import type { Metadata } from "next";

import { appConfig } from "@/lib/config";

export const metadata: Metadata = {
  title: `Terms & Scholarly Disclaimer — ${appConfig.appName}`,
  description:
    "Public Beta Terms of Use and Scholarly Disclaimer clarifying that Ky.ai is an educational reference tool and not a mufti or binding fatwa authority.",
};

export default function TermsPage() {
  return (
    <article className="mx-auto max-w-3xl space-y-6 rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-6 sm:p-8">
      <header className="space-y-2 border-b border-[var(--surface-border)] pb-4">
        <p className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-primary)]">
          Public Beta Legal &amp; Scholarly Notice
        </p>
        <h1 className="text-2xl font-bold tracking-tight text-[var(--ink-primary)]">
          Terms of Use &amp; Scholarly Disclaimer
        </h1>
        <p className="text-xs text-[var(--ink-secondary)]">
          Please read carefully before relying on information retrieved via {appConfig.appName}.
        </p>
      </header>

      <section className="space-y-2 text-sm leading-relaxed text-[var(--ink-secondary)]">
        <h2 className="text-base font-semibold text-[var(--ink-primary)]">
          1. Not a Mufti or Substitute for Qualified Scholars
        </h2>
        <p>
          {appConfig.appName} is an AI-assisted Islamic reference and educational research tool. It
          is <strong>not an autonomous mufti</strong>, does not issue binding fatwas, and is{" "}
          <strong>not a substitute for consulting qualified ulama</strong>, ustadz, or recognized
          religious authorities. No institutional religious endorsement or scholarly certification
          is implied unless explicitly documented on a verified source record.
        </p>
      </section>

      <section className="space-y-2 text-sm leading-relaxed text-[var(--ink-secondary)]">
        <h2 className="text-base font-semibold text-[var(--ink-primary)]">
          2. Madhhab Default &amp; Cross-Madhhab Transparency
        </h2>
        <p>
          By default, retrieval and grounded Q&amp;A prioritize the Shafi&apos;i school to reflect
          the primary audience context while preventing silent mixing of legal opinions. Users may
          explicitly select Hanafi, Maliki, Hanbali, or All Madhhabs to compare verified sources
          with clear school attribution.
        </p>
      </section>

      <section className="space-y-2 text-sm leading-relaxed text-[var(--ink-secondary)]">
        <h2 className="text-base font-semibold text-[var(--ink-primary)]">
          3. Honest Abstention &amp; High-Stakes Escalation Policy
        </h2>
        <p>
          Scholarly accuracy takes precedence over answer completion. If the curated corpus does
          not contain sufficient verified passages to support an answer, {appConfig.appName} will
          explicitly abstain rather than speculate. For high-stakes personal matters—including
          divorce (talak/khulu&apos;), inheritance (faraid/waris), child custody, criminal rulings,
          or medical/life crises—the platform displays a scholar escalation notice advising direct
          consultation with qualified scholars and competent authorities.
        </p>
      </section>

      <section className="space-y-2 text-sm leading-relaxed text-[var(--ink-secondary)]">
        <h2 className="text-base font-semibold text-[var(--ink-primary)]">
          4. Public Beta Limitations &amp; Source Verification
        </h2>
        <p>
          During Public Beta, the curated corpus is still growing and some passages may not yet
          include scanned page images or verified Indonesian translations. Always inspect the
          original Arabic text and bibliographic provenance via Living References before quoting or
          acting upon any excerpt.
        </p>
      </section>
    </article>
  );
}
