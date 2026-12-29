"use client";

import { useEffect, useId, useRef, useState, type ReactNode } from "react";

import { FEATURE_UNAVAILABLE_MESSAGE } from "@/lib/adminReview";

/* Large touch targets (min 48px) and high contrast for reviewers reading on phones. */
const BASE_BUTTON =
  "inline-flex min-h-12 items-center justify-center gap-2 rounded-xl px-5 py-3 text-base font-semibold transition-colors focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent-primary)] disabled:cursor-not-allowed disabled:opacity-50";

export const buttonClass = {
  primary: `${BASE_BUTTON} bg-[var(--accent-primary)] text-[var(--on-accent)] hover:opacity-90`,
  secondary: `${BASE_BUTTON} border-2 border-[var(--surface-border)] bg-[var(--surface-card)] text-[var(--ink-primary)] hover:bg-[var(--surface-subtle)]`,
  danger: `${BASE_BUTTON} bg-red-700 text-white hover:opacity-90`,
  warning: `${BASE_BUTTON} bg-amber-700 text-white hover:opacity-90`,
  link: "inline-flex min-h-12 items-center text-base font-semibold text-[var(--accent-primary)] underline underline-offset-4",
} as const;

export const inputClass =
  "block w-full min-h-12 rounded-xl border-2 border-[var(--surface-border)] bg-[var(--surface-paper)] px-4 py-3 text-base text-[var(--ink-primary)] focus:border-[var(--accent-primary)] focus:outline-none";

export const labelClass = "block text-base font-semibold text-[var(--ink-primary)]";

export function Card({
  title,
  description,
  children,
  testId,
  actions,
}: {
  title: string;
  description?: ReactNode;
  children: ReactNode;
  testId?: string;
  actions?: ReactNode;
}) {
  const headingId = useId();
  return (
    <section
      aria-labelledby={headingId}
      data-testid={testId}
      className="rounded-2xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-5 shadow-xs sm:p-6"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <h2 id={headingId} className="text-lg font-bold text-[var(--ink-primary)] sm:text-xl">
            {title}
          </h2>
          {description ? (
            <p className="text-base leading-relaxed text-[var(--ink-secondary)]">{description}</p>
          ) : null}
        </div>
        {actions}
      </div>
      <div className="mt-4">{children}</div>
    </section>
  );
}

type NoticeTone = "info" | "success" | "warning" | "error";

const NOTICE_TONES: Record<NoticeTone, string> = {
  info: "border-sky-300 bg-sky-50 text-sky-900",
  success: "border-emerald-300 bg-emerald-50 text-emerald-900",
  warning: "border-amber-300 bg-amber-50 text-amber-950",
  error: "border-red-300 bg-red-50 text-red-900",
};

export function Notice({
  tone = "info",
  children,
  testId,
}: {
  tone?: NoticeTone;
  children: ReactNode;
  testId?: string;
}) {
  return (
    <div
      role={tone === "error" ? "alert" : "status"}
      data-testid={testId}
      className={`rounded-xl border-2 px-4 py-3 text-base leading-relaxed ${NOTICE_TONES[tone]}`}
    >
      {children}
    </div>
  );
}

export function UnavailableNotice({ testId }: { testId?: string }) {
  return (
    <Notice tone="info" testId={testId ?? "feature-unavailable"}>
      {FEATURE_UNAVAILABLE_MESSAGE} Bagian ini akan tampil otomatis setelah tim teknis
      mengaktifkannya.
    </Notice>
  );
}

export function PasswordInput({
  id,
  value,
  onChange,
  autoComplete = "current-password",
  required = true,
  minLength,
  label = "Kata sandi",
}: {
  id: string;
  value: string;
  onChange: (value: string) => void;
  autoComplete?: string;
  required?: boolean;
  minLength?: number;
  label?: string;
}) {
  const [visible, setVisible] = useState(false);
  return (
    <div className="space-y-2">
      <label htmlFor={id} className={labelClass}>
        {label}
      </label>
      <div className="flex gap-2">
        <input
          id={id}
          type={visible ? "text" : "password"}
          value={value}
          onChange={(event) => onChange(event.target.value)}
          autoComplete={autoComplete}
          required={required}
          minLength={minLength}
          className={inputClass}
        />
        <button
          type="button"
          onClick={() => setVisible((v) => !v)}
          aria-pressed={visible}
          aria-controls={id}
          className={`${buttonClass.secondary} shrink-0 px-4`}
        >
          {visible ? "Sembunyikan" : "Tampilkan"}
        </button>
      </div>
    </div>
  );
}

export function ConfirmDialog({
  open,
  title,
  children,
  confirmLabel,
  cancelLabel = "Batal",
  confirmTone = "primary",
  confirmDisabled = false,
  busy = false,
  onConfirm,
  onCancel,
  testId,
}: {
  open: boolean;
  title: string;
  children: ReactNode;
  confirmLabel: string;
  cancelLabel?: string;
  confirmTone?: "primary" | "danger" | "warning";
  confirmDisabled?: boolean;
  busy?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
  testId?: string;
}) {
  const titleId = useId();
  const cancelRef = useRef<HTMLButtonElement>(null);
  const onCancelRef = useRef(onCancel);
  onCancelRef.current = onCancel;

  // Focus once when opened (not on every re-render, so typing in the dialog keeps focus).
  useEffect(() => {
    if (!open) return;
    cancelRef.current?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onCancelRef.current();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-4 sm:items-center">
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        data-testid={testId}
        className="w-full max-w-lg space-y-4 rounded-2xl bg-[var(--surface-card)] p-6 shadow-xl"
      >
        <h2 id={titleId} className="text-xl font-bold text-[var(--ink-primary)]">
          {title}
        </h2>
        <div className="space-y-3 text-base leading-relaxed text-[var(--ink-secondary)]">
          {children}
        </div>
        <div className="flex flex-col-reverse gap-3 sm:flex-row sm:justify-end">
          <button ref={cancelRef} type="button" onClick={onCancel} className={buttonClass.secondary}>
            {cancelLabel}
          </button>
          <button
            type="button"
            onClick={onConfirm}
            disabled={confirmDisabled || busy}
            className={buttonClass[confirmTone]}
          >
            {busy ? "Memproses..." : confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "-";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("id-ID", { dateStyle: "medium", timeStyle: "short" });
}

export function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined) return "-";
  return value.toLocaleString("id-ID");
}
