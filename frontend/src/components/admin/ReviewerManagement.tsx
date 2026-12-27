"use client";

import { useState, type FormEvent } from "react";

import { FEATURE_UNAVAILABLE_MESSAGE, isFeatureUnavailable } from "@/lib/adminReview";
import {
  MIN_PASSWORD_LENGTH,
  ROLE_OPTIONS,
  createReviewer,
  formatReviewerName,
  listReviewers,
  roleLabel,
  updateReviewer,
  type ReviewerProfile,
  type ReviewerRole,
  type ReviewerUpdatePayload,
} from "@/lib/auth";

import { useAdminSession } from "./AdminSession";
import { ResourceState } from "./ResourceState";
import {
  Card,
  ConfirmDialog,
  Notice,
  PasswordInput,
  buttonClass,
  formatDateTime,
  inputClass,
  labelClass,
} from "./ui";
import { useAdminResource } from "./useAdminResource";

function errorText(err: unknown): string {
  return isFeatureUnavailable(err) ? FEATURE_UNAVAILABLE_MESSAGE : (err as Error).message;
}

export function ReviewerManagement() {
  const { isAdmin, refreshDirectory } = useAdminSession();
  const reviewers = useAdminResource(listReviewers, isAdmin);
  const [flash, setFlash] = useState<string | null>(null);

  if (!isAdmin) {
    return (
      <Notice tone="info" testId="reviewers-admin-only">
        Halaman ini hanya untuk admin. Silakan hubungi admin Ky.ai bila perlu menambah reviewer.
      </Notice>
    );
  }

  const upsert = (profile: ReviewerProfile, message: string) => {
    const items = reviewers.data?.items ?? [];
    const exists = items.some((item) => item.id === profile.id);
    reviewers.setData({
      items: exists ? items.map((item) => (item.id === profile.id ? profile : item)) : [profile, ...items],
      total: (reviewers.data?.total ?? 0) + (exists ? 0 : 1),
    });
    setFlash(message);
    void refreshDirectory();
  };

  return (
    <div className="space-y-6" data-testid="reviewer-management">
      {flash ? <Notice tone="success">{flash}</Notice> : null}
      <AddReviewerForm onCreated={(p) => upsert(p, `Akun ${formatReviewerName(p)} berhasil dibuat.`)} />
      <Card title="Daftar reviewer" testId="reviewer-list-card">
        <ResourceState resource={reviewers} testId="reviewer-list">
          {(data) =>
            data.items.length === 0 ? (
              <p className="text-base">Belum ada reviewer.</p>
            ) : (
              <ul className="space-y-4" data-testid="reviewer-list">
                {data.items.map((reviewer) => (
                  <ReviewerRow key={reviewer.id} reviewer={reviewer} onUpdated={upsert} />
                ))}
              </ul>
            )
          }
        </ResourceState>
      </Card>
    </div>
  );
}

function RoleChooser({
  name,
  value,
  onChange,
}: {
  name: string;
  value: ReviewerRole;
  onChange: (role: ReviewerRole) => void;
}) {
  return (
    <fieldset className="space-y-2">
      <legend className={labelClass}>Peran</legend>
      {ROLE_OPTIONS.map((option) => (
        <label
          key={option.id}
          className={`flex min-h-12 cursor-pointer items-start gap-3 rounded-xl border-2 p-3 ${
            value === option.id ? "border-[var(--accent-primary)] bg-[var(--accent-subtle)]" : "border-[var(--surface-border)]"
          }`}
        >
          <input
            type="radio"
            name={name}
            value={option.id}
            checked={value === option.id}
            onChange={() => onChange(option.id)}
            className="mt-1 h-5 w-5"
          />
          <span>
            <span className="block text-base font-semibold">{option.label}</span>
            <span className="block text-sm text-[var(--ink-secondary)]">{option.explanation}</span>
          </span>
        </label>
      ))}
    </fieldset>
  );
}

function TextField({
  id,
  label,
  value,
  onChange,
  type = "text",
  required = false,
  hint,
}: {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  type?: string;
  required?: boolean;
  hint?: string;
}) {
  return (
    <div className="space-y-1">
      <label htmlFor={id} className={labelClass}>
        {label}
        {required ? " (wajib)" : ""}
      </label>
      <input id={id} type={type} value={value} required={required} onChange={(e) => onChange(e.target.value)} className={inputClass} />
      {hint ? <p className="text-sm text-[var(--ink-secondary)]">{hint}</p> : null}
    </div>
  );
}

function AddReviewerForm({ onCreated }: { onCreated: (profile: ReviewerProfile) => void }) {
  const { auth, apiBaseUrl, handleAuthError } = useAdminSession();
  const [open, setOpen] = useState(false);
  const [email, setEmail] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [honorific, setHonorific] = useState("");
  const [institution, setInstitution] = useState("");
  const [expertise, setExpertise] = useState("");
  const [role, setRole] = useState<ReviewerRole>("curator");
  const [password, setPassword] = useState("");
  const [coi, setCoi] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const valid = email.includes("@") && displayName.trim() && password.length >= MIN_PASSWORD_LENGTH;

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!valid) return;
    setBusy(true);
    setError(null);
    try {
      const profile = await createReviewer(
        auth,
        {
          email: email.trim(),
          display_name: displayName.trim(),
          honorific: honorific.trim() || null,
          institution: institution.trim() || null,
          expertise: expertise.trim() || null,
          role,
          password,
          conflict_of_interest_statement: coi.trim() || null,
        },
        apiBaseUrl,
      );
      onCreated(profile);
      setEmail("");
      setDisplayName("");
      setHonorific("");
      setInstitution("");
      setExpertise("");
      setPassword("");
      setCoi("");
      setRole("curator");
      setOpen(false);
    } catch (err) {
      if (handleAuthError(err)) return;
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  if (!open) {
    return (
      <button type="button" className={`${buttonClass.primary} text-lg`} onClick={() => setOpen(true)}>
        + Tambah reviewer
      </button>
    );
  }

  return (
    <Card title="Tambah reviewer" testId="add-reviewer-card">
      <form onSubmit={submit} className="space-y-4" noValidate>
        <TextField id="new-name" label="Nama lengkap" value={displayName} onChange={setDisplayName} required />
        <TextField id="new-honorific" label="Gelar / sapaan" value={honorific} onChange={setHonorific} hint="Contoh: KH., Ust., Ustadzah, Gus" />
        <TextField id="new-institution" label="Lembaga / pesantren" value={institution} onChange={setInstitution} />
        <TextField id="new-expertise" label="Keahlian" value={expertise} onChange={setExpertise} hint="Contoh: Fiqih Syafi'i, Ushul Fiqh" />
        <TextField id="new-email" label="Email untuk masuk" type="email" value={email} onChange={setEmail} required />
        <RoleChooser name="new-role" value={role} onChange={setRole} />
        <PasswordInput
          id="new-password"
          label={`Kata sandi awal (minimal ${MIN_PASSWORD_LENGTH} huruf)`}
          value={password}
          onChange={setPassword}
          autoComplete="new-password"
          minLength={MIN_PASSWORD_LENGTH}
        />
        <p className="text-sm text-[var(--ink-secondary)]">
          Sampaikan kata sandi ini langsung kepada yang bersangkutan (jangan lewat grup).
        </p>
        <div className="space-y-1">
          <label htmlFor="new-coi" className={labelClass}>
            Pernyataan konflik kepentingan
          </label>
          <textarea id="new-coi" rows={3} value={coi} onChange={(e) => setCoi(e.target.value)} className={inputClass} placeholder="Contoh: Saya pengasuh Pesantren X; tidak memeriksa karya guru saya sendiri." />
        </div>
        {error ? <Notice tone="error">{error}</Notice> : null}
        <div className="flex flex-col gap-3 sm:flex-row">
          <button type="submit" disabled={!valid || busy} className={buttonClass.primary}>
            {busy ? "Menyimpan..." : "Simpan reviewer"}
          </button>
          <button type="button" onClick={() => setOpen(false)} className={buttonClass.secondary}>
            Batal
          </button>
        </div>
      </form>
    </Card>
  );
}

function ReviewerRow({
  reviewer,
  onUpdated,
}: {
  reviewer: ReviewerProfile;
  onUpdated: (profile: ReviewerProfile, message: string) => void;
}) {
  const { auth, apiBaseUrl, handleAuthError, actor } = useAdminSession();
  const [mode, setMode] = useState<"view" | "edit" | "password">("view");
  const [confirmActive, setConfirmActive] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [displayName, setDisplayName] = useState(reviewer.display_name);
  const [honorific, setHonorific] = useState(reviewer.honorific ?? "");
  const [institution, setInstitution] = useState(reviewer.institution ?? "");
  const [expertise, setExpertise] = useState(reviewer.expertise ?? "");
  const [role, setRole] = useState<ReviewerRole>(reviewer.role);
  const [coi, setCoi] = useState("");
  const [newPassword, setNewPassword] = useState("");

  const name = formatReviewerName(reviewer);
  const isSelf = actor.actor_id === `reviewer:${reviewer.id}`;

  const patch = async (payload: ReviewerUpdatePayload, message: string) => {
    setBusy(true);
    setError(null);
    try {
      const updated = await updateReviewer(auth, reviewer.id, payload, apiBaseUrl);
      onUpdated(updated, message);
      setMode("view");
      setNewPassword("");
      setConfirmActive(false);
    } catch (err) {
      if (handleAuthError(err)) return;
      setError(errorText(err));
      setConfirmActive(false);
    } finally {
      setBusy(false);
    }
  };

  const saveEdit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const payload: ReviewerUpdatePayload = {
      display_name: displayName.trim(),
      honorific: honorific.trim() || null,
      institution: institution.trim() || null,
      expertise: expertise.trim() || null,
      role,
    };
    if (coi.trim()) payload.conflict_of_interest_statement = coi.trim();
    void patch(payload, `Data ${name} sudah diperbarui.`);
  };

  return (
    <li className="space-y-3 rounded-xl border border-[var(--surface-border)] p-4" data-testid="reviewer-row">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="text-lg font-semibold">{name}</p>
          <p className="text-base text-[var(--ink-secondary)]">
            {roleLabel(reviewer.role)}
            {reviewer.institution ? ` · ${reviewer.institution}` : ""}
            {reviewer.expertise ? ` · ${reviewer.expertise}` : ""}
          </p>
          <p className="text-sm text-[var(--ink-secondary)]">
            {reviewer.email} · terakhir masuk: {formatDateTime(reviewer.last_login_at)}
          </p>
        </div>
        <span
          className={`rounded-full px-3 py-1 text-sm font-semibold ${
            reviewer.is_active ? "bg-emerald-100 text-emerald-900" : "bg-gray-200 text-gray-800"
          }`}
        >
          {reviewer.is_active ? "Aktif" : "Nonaktif"}
        </span>
      </div>

      {mode === "view" ? (
        <div className="flex flex-wrap gap-2">
          <button type="button" className={buttonClass.secondary} onClick={() => setMode("edit")}>
            Ubah data
          </button>
          <button type="button" className={buttonClass.secondary} onClick={() => setMode("password")}>
            Atur ulang kata sandi
          </button>
          {!isSelf ? (
            <button
              type="button"
              className={reviewer.is_active ? buttonClass.danger : buttonClass.primary}
              onClick={() => setConfirmActive(true)}
            >
              {reviewer.is_active ? "Nonaktifkan" : "Aktifkan kembali"}
            </button>
          ) : null}
        </div>
      ) : null}

      {mode === "edit" ? (
        <form onSubmit={saveEdit} className="space-y-4">
          <TextField id={`edit-name-${reviewer.id}`} label="Nama lengkap" value={displayName} onChange={setDisplayName} required />
          <TextField id={`edit-honorific-${reviewer.id}`} label="Gelar / sapaan" value={honorific} onChange={setHonorific} />
          <TextField id={`edit-institution-${reviewer.id}`} label="Lembaga / pesantren" value={institution} onChange={setInstitution} />
          <TextField id={`edit-expertise-${reviewer.id}`} label="Keahlian" value={expertise} onChange={setExpertise} />
          <RoleChooser name={`edit-role-${reviewer.id}`} value={role} onChange={setRole} />
          <div className="space-y-1">
            <label htmlFor={`edit-coi-${reviewer.id}`} className={labelClass}>
              Pernyataan konflik kepentingan (isi untuk mengganti)
            </label>
            <textarea id={`edit-coi-${reviewer.id}`} rows={3} value={coi} onChange={(e) => setCoi(e.target.value)} className={inputClass} />
          </div>
          <div className="flex flex-col gap-3 sm:flex-row">
            <button type="submit" disabled={busy || !displayName.trim()} className={buttonClass.primary}>
              {busy ? "Menyimpan..." : "Simpan perubahan"}
            </button>
            <button type="button" onClick={() => setMode("view")} className={buttonClass.secondary}>
              Batal
            </button>
          </div>
        </form>
      ) : null}

      {mode === "password" ? (
        <div className="space-y-3">
          <PasswordInput
            id={`reset-password-${reviewer.id}`}
            label={`Kata sandi baru (minimal ${MIN_PASSWORD_LENGTH} huruf)`}
            value={newPassword}
            onChange={setNewPassword}
            autoComplete="new-password"
            minLength={MIN_PASSWORD_LENGTH}
          />
          <div className="flex flex-col gap-3 sm:flex-row">
            <button
              type="button"
              disabled={busy || newPassword.length < MIN_PASSWORD_LENGTH}
              onClick={() => void patch({ password: newPassword }, `Kata sandi ${name} sudah diganti.`)}
              className={buttonClass.primary}
            >
              Simpan kata sandi baru
            </button>
            <button type="button" onClick={() => setMode("view")} className={buttonClass.secondary}>
              Batal
            </button>
          </div>
        </div>
      ) : null}

      {error ? <Notice tone="error">{error}</Notice> : null}

      <ConfirmDialog
        open={confirmActive}
        title={reviewer.is_active ? `Nonaktifkan ${name}?` : `Aktifkan kembali ${name}?`}
        confirmLabel={reviewer.is_active ? "Ya, nonaktifkan" : "Ya, aktifkan"}
        confirmTone={reviewer.is_active ? "danger" : "primary"}
        busy={busy}
        onCancel={() => setConfirmActive(false)}
        onConfirm={() =>
          void patch(
            { is_active: !reviewer.is_active },
            reviewer.is_active ? `${name} sudah dinonaktifkan.` : `${name} sudah aktif kembali.`,
          )
        }
      >
        <p>
          {reviewer.is_active
            ? "Akun ini tidak bisa masuk lagi sampai diaktifkan kembali. Riwayat pemeriksaannya tetap tersimpan."
            : "Akun ini akan bisa masuk kembali dengan kata sandi terakhirnya."}
        </p>
      </ConfirmDialog>
    </li>
  );
}
