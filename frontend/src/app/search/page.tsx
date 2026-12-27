import type { Metadata } from "next";

import { SearchPanel } from "@/components/search/SearchPanel";
import { appConfig } from "@/lib/config";

export const metadata: Metadata = {
  title: `Cari di Kitab — ${appConfig.appName}`,
  description:
    "Cari kutipan kitab dalam bahasa Indonesia atau Arab, lengkap dengan nama kitab, halaman, dan status pemeriksaannya.",
};

export default function SearchPage() {
  return (
    <div className="space-y-6">
      <section className="space-y-2">
        <h1 className="text-2xl font-bold tracking-tight text-[var(--ink-primary)] sm:text-3xl">
          Cari di Kitab
        </h1>
        <p className="max-w-2xl text-base leading-relaxed text-[var(--ink-secondary)]">
          Halaman ini menampilkan kutipan kitab apa adanya, tanpa ringkasan AI. Setiap hasil
          bisa dibuka sampai ke halaman kitabnya.
        </p>
      </section>

      <SearchPanel />
    </div>
  );
}
