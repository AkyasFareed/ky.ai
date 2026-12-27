"use client";

import Link from "next/link";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";

import { AdminApiError, type AdminAuthCredentials } from "@/lib/adminReview";
import {
  clearSession,
  fetchCurrentActor,
  fetchReviewerDirectory,
  greetingName,
  isDevModeAvailable,
  loadSession,
  login,
  roleLabel,
  saveSession,
  type CurrentActor,
  type LoginResponse,
  type ReviewerDirectoryEntry,
} from "@/lib/auth";
import { appConfig } from "@/lib/config";

import { buttonClass, inputClass, labelClass, Notice, PasswordInput } from "./ui";

export const SESSION_EXPIRED_MESSAGE = "Sesi berakhir, silakan masuk lagi.";
const WRONG_CREDENTIALS_MESSAGE = "Email atau kata sandi salah.";

export interface AdminSessionValue {
  auth: AdminAuthCredentials;
  actor: CurrentActor;
  directory: ReviewerDirectoryEntry[];
  apiBaseUrl: string;
  isAdmin: boolean;
  canVerifyScholarly: boolean;
  logout: (message?: string) => void;
  /** Returns true when the error was a 401 and the session has been ended. */
  handleAuthError: (error: unknown) => boolean;
  refreshDirectory: () => Promise<void>;
}

const AdminSessionContext = createContext<AdminSessionValue | null>(null);

export function useAdminSession(): AdminSessionValue {
  const value = useContext(AdminSessionContext);
  if (!value) {
    throw new Error("useAdminSession must be used inside <AdminGate>.");
  }
  return value;
}

function actorFromLogin(response: LoginResponse): CurrentActor {
  return {
    actor_id: `reviewer:${response.reviewer.id}`,
    actor_type: "reviewer_session",
    display_name: response.reviewer.display_name,
    roles: [response.reviewer.role],
    can_verify_scholarly_attribution: response.reviewer.role === "scholar_reviewer",
    reviewer: response.reviewer,
  };
}

type GateState =
  | { phase: "checking" }
  | { phase: "signed_out"; notice: string | null }
  | { phase: "signed_in"; auth: AdminAuthCredentials; actor: CurrentActor };

interface AdminGateProps {
  children: ReactNode;
  apiBaseUrl?: string;
  /** Override for tests; defaults to NODE_ENV === "development". */
  allowDevMode?: boolean;
}

export function AdminGate({ children, apiBaseUrl = appConfig.apiBaseUrl, allowDevMode }: AdminGateProps) {
  const [state, setState] = useState<GateState>({ phase: "checking" });
  const [directory, setDirectory] = useState<ReviewerDirectoryEntry[]>([]);
  const devModeAllowed = allowDevMode ?? isDevModeAvailable();

  const loadDirectory = useCallback(
    async (auth: AdminAuthCredentials) => {
      try {
        const res = await fetchReviewerDirectory(auth, apiBaseUrl);
        setDirectory(res.items ?? []);
      } catch {
        // The directory is a convenience for showing names; never block review on it.
        setDirectory([]);
      }
    },
    [apiBaseUrl],
  );

  const logout = useCallback((message?: string) => {
    clearSession();
    setDirectory([]);
    setState({ phase: "signed_out", notice: message ?? null });
  }, []);

  const signIn = useCallback(
    (auth: AdminAuthCredentials, actor: CurrentActor) => {
      setState({ phase: "signed_in", auth, actor });
      void loadDirectory(auth);
    },
    [loadDirectory],
  );

  // Restore an existing tab session (sessionStorage is cleared when the tab closes).
  useEffect(() => {
    const stored = loadSession();
    if (!stored) {
      setState({ phase: "signed_out", notice: null });
      return;
    }
    let cancelled = false;
    fetchCurrentActor(stored.auth, apiBaseUrl)
      .then((actor) => {
        if (!cancelled) signIn(stored.auth, actor);
      })
      .catch((error: unknown) => {
        if (cancelled) return;
        clearSession();
        setState({
          phase: "signed_out",
          notice:
            error instanceof AdminApiError && error.status === 401
              ? SESSION_EXPIRED_MESSAGE
              : error instanceof Error
                ? error.message
                : null,
        });
      });
    return () => {
      cancelled = true;
    };
  }, [apiBaseUrl, signIn]);

  const handleAuthError = useCallback(
    (error: unknown) => {
      if (error instanceof AdminApiError && error.status === 401) {
        logout(SESSION_EXPIRED_MESSAGE);
        return true;
      }
      return false;
    },
    [logout],
  );

  const value = useMemo<AdminSessionValue | null>(() => {
    if (state.phase !== "signed_in") return null;
    return {
      auth: state.auth,
      actor: state.actor,
      directory,
      apiBaseUrl,
      isAdmin: state.actor.roles.includes("admin"),
      canVerifyScholarly: state.actor.can_verify_scholarly_attribution,
      logout,
      handleAuthError,
      refreshDirectory: () => loadDirectory(state.auth),
    };
  }, [state, directory, apiBaseUrl, logout, handleAuthError, loadDirectory]);

  if (state.phase === "checking") {
    return (
      <p className="text-base text-[var(--ink-secondary)]" data-testid="admin-session-checking">
        Memuat...
      </p>
    );
  }

  if (state.phase === "signed_out" || !value) {
    return (
      <LoginForm
        apiBaseUrl={apiBaseUrl}
        notice={state.phase === "signed_out" ? state.notice : null}
        devModeAllowed={devModeAllowed}
        onSignedIn={signIn}
      />
    );
  }

  return (
    <AdminSessionContext.Provider value={value}>
      <AdminShell>{children}</AdminShell>
    </AdminSessionContext.Provider>
  );
}

function LoginForm({
  apiBaseUrl,
  notice,
  devModeAllowed,
  onSignedIn,
}: {
  apiBaseUrl: string;
  notice: string | null;
  devModeAllowed: boolean;
  onSignedIn: (auth: AdminAuthCredentials, actor: CurrentActor) => void;
}) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [devKey, setDevKey] = useState("");

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!email.trim() || !password) return;
    setBusy(true);
    setError(null);
    try {
      const response = await login(email.trim(), password, apiBaseUrl);
      const auth: AdminAuthCredentials = { mode: "bearer", token: response.access_token };
      saveSession({
        auth,
        expiresAt: response.expires_in > 0 ? Date.now() + response.expires_in * 1000 : null,
      });
      let actor = actorFromLogin(response);
      try {
        actor = await fetchCurrentActor(auth, apiBaseUrl);
      } catch {
        // Fall back to the profile returned by /auth/login.
      }
      setPassword("");
      onSignedIn(auth, actor);
    } catch (err) {
      if (err instanceof AdminApiError && err.status === 401) {
        setError(err.message || WRONG_CREDENTIALS_MESSAGE);
      } else if (err instanceof AdminApiError && err.code === "login_not_configured") {
        setError("Fitur masuk belum diatur di server. Hubungi admin teknis Ky.ai.");
      } else if (err instanceof AdminApiError && err.status === 503) {
        setError("Fitur masuk belum aktif di server. Hubungi admin teknis Ky.ai.");
      } else {
        setError(err instanceof Error ? err.message : "Gagal masuk. Silakan coba lagi.");
      }
    } finally {
      setBusy(false);
    }
  };

  const handleDevKey = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const token = devKey.trim();
    if (!token) return;
    setBusy(true);
    setError(null);
    const auth: AdminAuthCredentials = { mode: "api_key", token };
    try {
      const actor = await fetchCurrentActor(auth, apiBaseUrl);
      saveSession({ auth, expiresAt: null });
      setDevKey("");
      onSignedIn(auth, actor);
    } catch (err) {
      setError(
        err instanceof AdminApiError && err.status === 401
          ? "Kunci pengembang tidak diterima server."
          : err instanceof Error
            ? err.message
            : "Gagal masuk.",
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <section
      data-testid="admin-login"
      aria-labelledby="admin-login-heading"
      className="mx-auto w-full max-w-md space-y-5 rounded-2xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-6 shadow-xs"
    >
      <div className="space-y-2">
        <h2 id="admin-login-heading" className="text-2xl font-bold text-[var(--ink-primary)]">
          Masuk
        </h2>
        <p className="text-base leading-relaxed text-[var(--ink-secondary)]">
          Halaman ini untuk kurator, reviewer ilmiah, dan pengelola Ky.ai. Akun dibuatkan oleh
          admin.
        </p>
      </div>

      {notice ? <Notice tone="warning">{notice}</Notice> : null}
      {error ? <Notice tone="error">{error}</Notice> : null}

      <form onSubmit={handleSubmit} className="space-y-4" noValidate>
        <div className="space-y-2">
          <label htmlFor="login-email" className={labelClass}>
            Email
          </label>
          <input
            id="login-email"
            type="email"
            inputMode="email"
            autoComplete="username"
            required
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            className={inputClass}
          />
        </div>
        <PasswordInput id="login-password" value={password} onChange={setPassword} />
        <button
          type="submit"
          disabled={busy || !email.trim() || !password}
          className={`${buttonClass.primary} w-full text-lg`}
        >
          {busy ? "Sedang masuk..." : "Masuk"}
        </button>
      </form>
      <p className="text-sm text-[var(--ink-secondary)]">
        Lupa kata sandi? Hubungi admin Ky.ai untuk mengatur ulang.
      </p>

      {devModeAllowed ? (
        <details className="rounded-xl border border-dashed border-[var(--surface-border)] p-3 text-sm">
          <summary className="cursor-pointer font-medium text-[var(--ink-secondary)]">
            Mode pengembang
          </summary>
          <form onSubmit={handleDevKey} className="mt-3 space-y-3">
            <p className="text-[var(--ink-secondary)]">
              Hanya untuk server lokal. Kunci disimpan sementara di tab ini dan terhapus saat Keluar.
            </p>
            <label htmlFor="dev-admin-key" className="block font-medium">
              Kunci admin pengembang
            </label>
            <input
              id="dev-admin-key"
              type="password"
              autoComplete="off"
              value={devKey}
              onChange={(event) => setDevKey(event.target.value)}
              className={inputClass}
            />
            <button type="submit" disabled={busy || !devKey.trim()} className={buttonClass.secondary}>
              Masuk dengan kunci pengembang
            </button>
          </form>
        </details>
      ) : null}
    </section>
  );
}

function AdminShell({ children }: { children: ReactNode }) {
  const { actor, isAdmin, logout } = useAdminSession();
  const roles = actor.roles.map(roleLabel).join(", ");
  return (
    <div className="space-y-6">
      <div
        data-testid="admin-shell"
        className="flex flex-col gap-4 rounded-2xl border border-[var(--surface-border)] bg-[var(--accent-subtle)] p-4 sm:flex-row sm:items-center sm:justify-between"
      >
        <div>
          <p className="text-lg font-bold text-[var(--ink-primary)]" data-testid="admin-greeting">
            Assalamu&apos;alaikum, {greetingName(actor)}
          </p>
          {roles ? <p className="text-base text-[var(--ink-secondary)]">Peran: {roles}</p> : null}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <nav aria-label="Menu pengelola" className="flex flex-wrap gap-2">
            <Link href="/admin" className={buttonClass.secondary}>
              Dasbor Pemilik
            </Link>
            <Link href="/admin/review" className={buttonClass.secondary}>
              Periksa Kutipan
            </Link>
            {isAdmin ? (
              <Link href="/admin/reviewers" className={buttonClass.secondary}>
                Kelola Reviewer
              </Link>
            ) : null}
          </nav>
          <button type="button" onClick={() => logout()} className={buttonClass.secondary}>
            Keluar
          </button>
        </div>
      </div>
      {children}
    </div>
  );
}
