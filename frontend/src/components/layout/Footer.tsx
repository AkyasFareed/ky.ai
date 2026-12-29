import Link from "next/link";

import { appConfig } from "@/lib/config";

export function Footer() {
  return (
    <footer className="border-t border-[var(--surface-border)] bg-transparent">
      <div className="mx-auto flex max-w-5xl flex-col gap-3 px-4 py-5 text-sm text-[var(--ink-secondary)] sm:px-6 lg:px-10">
        <p>
          {appConfig.appName} mengutip kitab, bukan berfatwa. Untuk kasus pribadi, silakan
          bertanya langsung kepada kyai/ustadz setempat.
        </p>
        <nav aria-label="Tautan informasi" className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <Link href="/tentang" className="underline-offset-2 hover:text-[var(--accent-primary)] hover:underline">
            Bagaimana Ky.ai bekerja
          </Link>
          <Link href="/privacy" className="underline-offset-2 hover:text-[var(--accent-primary)] hover:underline">
            Kebijakan Privasi
          </Link>
          <Link href="/terms" className="underline-offset-2 hover:text-[var(--accent-primary)] hover:underline">
            Ketentuan &amp; Penafian
          </Link>
          <Link href="/admin/review" className="underline-offset-2 hover:text-[var(--accent-primary)] hover:underline md:hidden">
            Halaman reviewer
          </Link>
        </nav>
      </div>
    </footer>
  );
}
