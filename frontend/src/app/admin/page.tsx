import type { Metadata } from "next";

import { AdminDashboard } from "@/components/admin/AdminDashboard";
import { AdminGate } from "@/components/admin/AdminSession";
import { appConfig } from "@/lib/config";

export const metadata: Metadata = {
  title: `Dasbor Pemilik — ${appConfig.appName}`,
  description: "Ringkasan pengambilan kitab, pemeriksaan kutipan, lisensi, dan pemakaian AI.",
  robots: { index: false, follow: false },
};

export default function AdminOwnerPage() {
  return (
    <div className="space-y-6">
      <section className="space-y-2">
        <h1 className="text-2xl font-bold tracking-tight text-[var(--ink-primary)] sm:text-3xl">
          Dasbor Pemilik
        </h1>
        <p className="max-w-2xl text-base leading-relaxed text-[var(--ink-secondary)]">
          Lihat berapa kitab yang sudah diambil, berapa kutipan yang sudah diperiksa ulama dan tampil
          ke publik, serta hentikan pengambilan otomatis bila perlu.
        </p>
      </section>
      <AdminGate>
        <AdminDashboard />
      </AdminGate>
    </div>
  );
}
