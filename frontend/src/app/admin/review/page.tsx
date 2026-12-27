import type { Metadata } from "next";

import { AdminGate } from "@/components/admin/AdminSession";
import { ReviewerDashboard } from "@/components/review/ReviewerDashboard";
import { appConfig } from "@/lib/config";

export const metadata: Metadata = {
  title: `Periksa Kutipan — ${appConfig.appName}`,
  description: "Pemeriksaan kutipan kitab oleh kurator dan reviewer ilmiah sebelum tampil ke publik.",
  robots: { index: false, follow: false },
};

export default function AdminReviewPage() {
  return (
    <div className="space-y-6">
      <section className="space-y-2">
        <h1 className="text-2xl font-bold tracking-tight text-[var(--ink-primary)] sm:text-3xl">
          Periksa Kutipan
        </h1>
        <p className="max-w-2xl text-base leading-relaxed text-[var(--ink-secondary)]">
          Setiap kutipan diperiksa langkah demi langkah: teks Arab, judul &amp; halaman, terjemahan,
          lalu isi hukum oleh reviewer ilmiah. Kutipan baru tampil ke publik setelah diperiksa dua orang
          berbeda.
        </p>
      </section>
      <AdminGate>
        <ReviewerDashboard />
      </AdminGate>
    </div>
  );
}
