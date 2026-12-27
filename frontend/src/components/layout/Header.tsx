import Link from "next/link";

import { appConfig } from "@/lib/config";

const NAV_LINKS = [
  { href: "/", label: "Beranda" },
  { href: "/ask", label: "Tanya Ky.ai" },
  { href: "/search", label: "Cari di Kitab" },
  { href: "/tentang", label: "Cara Kerja" },
] as const;

export function Header() {
  return (
    <header className="border-b border-[var(--surface-border)] bg-[var(--surface-card)]">
      <div className="mx-auto flex max-w-4xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6 lg:px-8">
        <Link href="/" className="flex items-center gap-3">
          <div
            aria-hidden="true"
            className="flex h-10 w-10 items-center justify-center rounded-lg bg-[var(--accent-primary)] text-base font-semibold text-white"
          >
            Ky
          </div>
          <div>
            <p className="text-lg font-semibold tracking-tight text-[var(--ink-primary)]">
              {appConfig.appName}
            </p>
            <p className="text-xs text-[var(--ink-secondary)]">
              Madzhab Syafi&apos;i · Merujuk tradisi keilmuan NU
            </p>
          </div>
        </Link>

        <div className="flex w-full flex-wrap items-center justify-between gap-3 sm:w-auto sm:justify-end">
          <nav aria-label="Menu utama" className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
            {NAV_LINKS.map((link) => (
              <Link
                key={link.href}
                href={link.href}
                className="py-1 font-medium text-[var(--ink-primary)] transition-colors hover:text-[var(--accent-primary)] hover:underline"
              >
                {link.label}
              </Link>
            ))}
          </nav>
          <Link
            href="/admin/review"
            className="rounded-full border border-[var(--surface-border)] px-3 py-1 text-xs font-medium text-[var(--ink-secondary)] transition-colors hover:border-[var(--accent-primary)] hover:text-[var(--accent-primary)]"
          >
            Masuk Reviewer
          </Link>
        </div>
      </div>
    </header>
  );
}
