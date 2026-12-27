"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { isFeatureUnavailable, type AdminAuthCredentials } from "@/lib/adminReview";

import { useAdminSession } from "./AdminSession";

export interface AdminResource<T> {
  data: T | null;
  loading: boolean;
  error: string | null;
  /** True when the server answered 404/503: the feature is not deployed yet. */
  unavailable: boolean;
  /** True when the server answered 403 for this account. */
  forbidden: boolean;
  reload: () => Promise<void>;
  setData: (value: T) => void;
}

/**
 * Load one independent dashboard section. Each section fails on its own, so a
 * backend that has not shipped an endpoint yet only hides that one card.
 */
export function useAdminResource<T>(
  loader: (auth: AdminAuthCredentials, baseUrl: string) => Promise<T>,
  enabled: boolean = true,
): AdminResource<T> {
  const { auth, apiBaseUrl, handleAuthError } = useAdminSession();
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(enabled);
  const [error, setError] = useState<string | null>(null);
  const [unavailable, setUnavailable] = useState(false);
  const [forbidden, setForbidden] = useState(false);
  const loaderRef = useRef(loader);
  loaderRef.current = loader;

  const reload = useCallback(async () => {
    if (!enabled) return;
    setLoading(true);
    setError(null);
    try {
      const result = await loaderRef.current(auth, apiBaseUrl);
      setData(result);
      setUnavailable(false);
      setForbidden(false);
    } catch (err) {
      if (handleAuthError(err)) return;
      if (isFeatureUnavailable(err)) {
        setUnavailable(true);
      } else if ((err as { status?: number })?.status === 403) {
        setForbidden(true);
      } else {
        setError(err instanceof Error ? err.message : "Gagal memuat data.");
      }
    } finally {
      setLoading(false);
    }
  }, [auth, apiBaseUrl, enabled, handleAuthError]);

  useEffect(() => {
    void reload();
  }, [reload]);

  return { data, loading, error, unavailable, forbidden, reload, setData };
}
