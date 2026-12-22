import type { Metadata } from "next";

import { AdminDashboard } from "@/components/admin/AdminDashboard";
import { appConfig } from "@/lib/config";

export const metadata: Metadata = {
  title: `Admin Operations — ${appConfig.appName}`,
  description:
    "Operational telemetry, database corpus counts, pgvector embedding synchronization, and reviewer queue access.",
};

export default function AdminOpsPage() {
  return (
    <div className="space-y-6">
      <section className="space-y-2">
        <p className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-primary)]">
          Platform Operations &amp; Telemetry
        </p>
        <h1 className="text-2xl font-bold tracking-tight text-[var(--ink-primary)] sm:text-3xl">
          Admin Operations Dashboard
        </h1>
        <p className="max-w-2xl text-sm leading-relaxed text-[var(--ink-secondary)]">
          Monitor live system connectivity, verified knowledge base counts, staging queue status,
          runtime API metrics, and trigger pgvector embedding synchronization.
        </p>
      </section>

      <AdminDashboard />
    </div>
  );
}
