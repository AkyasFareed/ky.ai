"use client";

import { useEffect, useState } from "react";

import { fetchSystemHealth, type SystemHealthSnapshot } from "@/lib/api";
import { appConfig } from "@/lib/config";

interface SystemStatusCardProps {
  initialHealth?: SystemHealthSnapshot;
}

export function SystemStatusCard({ initialHealth }: SystemStatusCardProps) {
  const [health, setHealth] = useState<SystemHealthSnapshot | null>(initialHealth ?? null);
  const [loading, setLoading] = useState<boolean>(initialHealth === undefined);

  useEffect(() => {
    if (initialHealth !== undefined) {
      return;
    }

    const controller = new AbortController();
    fetchSystemHealth(appConfig.apiBaseUrl, controller.signal)
      .then((snapshot) => {
        setHealth(snapshot);
      })
      .finally(() => {
        setLoading(false);
      });

    return () => controller.abort();
  }, [initialHealth]);

  return (
    <section
      aria-labelledby="system-status-heading"
      className="rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-6 shadow-xs"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2
          id="system-status-heading"
          className="text-base font-semibold text-[var(--ink-primary)]"
        >
          Platform Connectivity
        </h2>
        <span className="font-mono text-xs text-[var(--ink-secondary)]">
          {appConfig.apiBaseUrl}
        </span>
      </div>

      {loading ? (
        <p className="mt-4 text-sm text-[var(--ink-secondary)]">
          Checking backend and database health...
        </p>
      ) : (
        <dl className="mt-4 grid gap-4 sm:grid-cols-2">
          <div className="rounded-lg border border-[var(--surface-border)] p-4">
            <dt className="text-xs font-medium uppercase tracking-wide text-[var(--ink-secondary)]">
              Backend API
            </dt>
            <dd className="mt-1 flex items-center gap-2 text-sm font-medium">
              <span
                className={`inline-block h-2.5 w-2.5 rounded-full ${
                  health?.apiReachable ? "bg-emerald-600" : "bg-amber-500"
                }`}
              />
              {health?.apiReachable
                ? `Healthy (v${health.api?.version ?? "0.1.0"})`
                : "Unavailable"}
            </dd>
          </div>

          <div className="rounded-lg border border-[var(--surface-border)] p-4">
            <dt className="text-xs font-medium uppercase tracking-wide text-[var(--ink-secondary)]">
              PostgreSQL + pgvector
            </dt>
            <dd className="mt-1 flex items-center gap-2 text-sm font-medium">
              <span
                className={`inline-block h-2.5 w-2.5 rounded-full ${
                  health?.databaseReachable ? "bg-emerald-600" : "bg-amber-500"
                }`}
              />
              {health?.databaseReachable
                ? `Connected (${health.database?.latency_ms ?? 0} ms${
                    health.database?.pgvector_enabled ? " · pgvector active" : ""
                  })`
                : "Unavailable"}
            </dd>
          </div>
        </dl>
      )}
    </section>
  );
}
