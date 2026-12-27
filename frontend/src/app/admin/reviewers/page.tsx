import type { Metadata } from "next";

import { AdminGate } from "@/components/admin/AdminSession";
import { ReviewerManagement } from "@/components/admin/ReviewerManagement";
import { appConfig } from "@/lib/config";

export const metadata: Metadata = {
  title: `Kelola Reviewer — ${appConfig.appName}`,
  description: "Tambah, ubah, dan nonaktifkan akun kurator serta reviewer ilmiah.",
  robots: { index: false, follow: false },
};

export default function AdminReviewersPage() {
  return (
    <div className="space-y-6">
      <section className="space-y-2">
        <h1 className="text-2xl font-bold tracking-tight text-[var(--ink-primary)] sm:text-3xl">
          Kelola Reviewer
        </h1>
        <p className="max-w-2xl text-base leading-relaxed text-[var(--ink-secondary)]">
          Daftarkan kurator dan reviewer ilmiah (kyai/ustadz). Setiap pemeriksaan tercatat atas nama
          masing-masing.
        </p>
      </section>
      <AdminGate>
        <ReviewerManagement />
      </AdminGate>
    </div>
  );
}
