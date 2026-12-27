"use client";

import type { ReactNode } from "react";

import { Notice, UnavailableNotice, buttonClass } from "./ui";
import type { AdminResource } from "./useAdminResource";

/** Shared loading / not-yet-active / no-permission / error states for a dashboard card. */
export function ResourceState<T>({
  resource,
  children,
  testId,
}: {
  resource: AdminResource<T>;
  children: (data: T) => ReactNode;
  testId?: string;
}) {
  if (resource.unavailable) return <UnavailableNotice testId={testId ? `${testId}-unavailable` : undefined} />;
  if (resource.forbidden) {
    return <Notice tone="info">Bagian ini hanya dapat dilihat oleh admin.</Notice>;
  }
  if (resource.error) {
    return (
      <div className="space-y-3">
        <Notice tone="error">{resource.error}</Notice>
        <button type="button" className={buttonClass.secondary} onClick={() => void resource.reload()}>
          Coba lagi
        </button>
      </div>
    );
  }
  if (resource.data === null) {
    return <p className="text-base text-[var(--ink-secondary)]">Memuat...</p>;
  }
  return <>{children(resource.data)}</>;
}
