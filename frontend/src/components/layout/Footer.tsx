import Link from "next/link";

import { appConfig } from "@/lib/config";

export function Footer() {
  return (
    <footer className="border-t border-[var(--surface-border)] bg-[var(--surface-card)]">
      <div className="mx-auto flex max-w-5xl flex-col gap-2 px-4 py-5 text-xs text-[var(--ink-secondary)] sm:flex-row sm:items-center sm:justify-between sm:px-6 lg:px-8">
        <p>
          {appConfig.appName} — Curated, traceable Islamic knowledge infrastructure.
        </p>
        <div className="flex flex-wrap items-center gap-4">
          <p>Accuracy over answer completion · Not a substitute for a qualified scholar.</p>
          <nav aria-label="Legal navigation" className="flex items-center gap-3">
            <Link href="/privacy" className="underline-offset-2 hover:text-[var(--accent-primary)] hover:underline">
              Privacy Policy
            </Link>
            <Link href="/terms" className="underline-offset-2 hover:text-[var(--accent-primary)] hover:underline">
              Terms &amp; Disclaimer
            </Link>
          </nav>
        </div>
      </div>
    </footer>
  );
}
