import Link from "next/link";

import { appConfig } from "@/lib/config";

export function Header() {
  return (
    <header className="border-b border-[var(--surface-border)] bg-[var(--surface-card)]">
      <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-4 px-4 py-4 sm:px-6 lg:px-8">
        <Link href="/" className="flex items-center gap-3">
          <div
            aria-hidden="true"
            className="flex h-9 w-9 items-center justify-center rounded-lg bg-[var(--accent-primary)] text-sm font-semibold text-white"
          >
            IA
          </div>
          <div>
            <p className="text-base font-semibold tracking-tight text-[var(--ink-primary)]">
              {appConfig.appName}
            </p>
            <p className="text-xs text-[var(--ink-secondary)]">
              Curated Islamic Library · Verified Retrieval
            </p>
          </div>
        </Link>

        <div className="flex flex-wrap items-center gap-4">
          <nav aria-label="Primary navigation" className="flex items-center gap-4 text-sm">
            <Link
              href="/"
              className="font-medium text-[var(--ink-secondary)] transition-colors hover:text-[var(--accent-primary)]"
            >
              Home
            </Link>
            <Link
              href="/ask"
              className="font-medium text-[var(--ink-primary)] transition-colors hover:text-[var(--accent-primary)]"
            >
              Ask Ky.ai
            </Link>
            <Link
              href="/search"
              className="font-medium text-[var(--ink-secondary)] transition-colors hover:text-[var(--accent-primary)]"
            >
              Evidence Search
            </Link>
            <Link
              href="/admin/review"
              className="font-medium text-[var(--ink-secondary)] transition-colors hover:text-[var(--accent-primary)]"
            >
              Reviewer Queue
            </Link>
            <Link
              href="/admin"
              className="font-medium text-[var(--ink-secondary)] transition-colors hover:text-[var(--accent-primary)]"
            >
              Admin Ops
            </Link>
          </nav>

          <span className="rounded-full bg-[var(--accent-subtle)] px-3 py-1 text-xs font-medium text-[var(--accent-primary)]">
            Default Madhhab: Shafi&apos;i
          </span>
        </div>
      </div>
    </header>
  );
}
