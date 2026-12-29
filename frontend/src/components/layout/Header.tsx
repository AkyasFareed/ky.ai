import Link from "next/link";

import { appConfig } from "@/lib/config";

import { IconBook, IconChat, IconHome, IconInfo, IconPlus, IconSearch, IconShield, KyMark } from "./icons";

const NAV_LINKS = [
  { href: "/", label: "Beranda", Icon: IconHome },
  { href: "/ask", label: "Tanya Ky.ai", Icon: IconChat },
  { href: "/search", label: "Cari di Kitab", Icon: IconSearch },
  { href: "/tentang", label: "Cara Kerja", Icon: IconInfo },
] as const;

/**
 * App shell navigation. On desktop it is a fixed left sidebar (like a creative-tool
 * workspace); on phones the same markup becomes a compact top bar with a scrollable menu.
 */
export function Header() {
  return (
    <header className="sticky top-0 z-30 border-b border-[var(--surface-border)] bg-[var(--surface-sidebar)]/95 backdrop-blur md:fixed md:inset-y-0 md:left-0 md:w-64 md:border-b-0 md:border-r">
      <div className="flex h-full flex-col gap-3 px-3 py-3 md:gap-5 md:px-4 md:py-5">
        <Link href="/" className="flex items-center gap-2.5 rounded-xl px-1 py-1">
          <KyMark />
          <div className="min-w-0">
            <p className="text-lg font-bold tracking-tight text-[var(--ink-primary)]">
              {appConfig.appName}
            </p>
            <p className="text-xs leading-snug text-[var(--ink-secondary)]">
              Madzhab Syafi&apos;i · Merujuk tradisi keilmuan NU
            </p>
          </div>
        </Link>

        <Link
          href="/ask"
          aria-label="Pertanyaan baru"
          className="hidden min-h-11 items-center gap-3 rounded-xl px-2 py-1.5 text-sm font-semibold text-[var(--ink-primary)] transition-colors hover:bg-[var(--surface-subtle)] md:flex"
        >
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[var(--gold)] text-[var(--on-gold)]">
            <IconPlus size={18} />
          </span>
          Pertanyaan baru
        </Link>

        <nav aria-label="Menu utama" className="-mx-1 overflow-x-auto md:mx-0 md:overflow-visible">
          <ul className="flex gap-1 md:flex-col">
            {NAV_LINKS.map(({ href, label, Icon }) => (
              <li key={href}>
                <Link
                  href={href}
                  className="flex min-h-10 items-center gap-3 whitespace-nowrap rounded-lg px-3 py-2 text-sm font-medium text-[var(--ink-secondary)] transition-colors hover:bg-[var(--surface-subtle)] hover:text-[var(--ink-primary)]"
                >
                  <Icon size={18} />
                  {label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>

        <div className="hidden border-t border-[var(--surface-border)] pt-4 md:block">
          <p className="px-3 text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
            Sumber rujukan
          </p>
          <ul className="mt-2 space-y-1 px-3 text-sm text-[var(--ink-secondary)]">
            <li className="flex items-center gap-2">
              <IconBook size={16} /> Kitab dari Maktabah Syamilah
            </li>
            <li className="flex items-center gap-2">
              <IconShield size={16} /> Diperiksa reviewer bernama
            </li>
          </ul>
        </div>

        <div className="mt-auto hidden md:block">
          <Link
            href="/admin/review"
            className="flex min-h-10 items-center justify-center rounded-lg border border-[var(--surface-border)] px-3 py-2 text-xs font-medium text-[var(--ink-secondary)] transition-colors hover:border-[var(--accent-primary)] hover:text-[var(--accent-primary)]"
          >
            Masuk Reviewer
          </Link>
        </div>
      </div>
    </header>
  );
}
