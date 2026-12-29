import Link from "next/link";

/** Thin top strip with the beta notice, like a workspace announcement bar. */
export function TopBar() {
  return (
    <div className="hidden px-6 pt-4 md:block lg:px-10">
      <div className="mx-auto flex max-w-3xl items-center justify-center gap-3 rounded-full border border-[var(--surface-border)] bg-[var(--surface-card)]/80 px-4 py-2 text-sm">
        <span className="rounded-md bg-[var(--gold-soft)] px-2 py-0.5 text-xs font-bold uppercase tracking-wide text-[var(--gold)]">
          Beta publik
        </span>
        <span className="text-[var(--ink-secondary)]">
          Jawaban selalu diberi label: dari kitab, dicek otomatis, atau penjelasan umum.
        </span>
        <Link href="/tentang" className="font-semibold text-[var(--accent-primary)] hover:underline">
          Pelajari
        </Link>
      </div>
    </div>
  );
}
