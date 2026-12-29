"use client";

import Link from "next/link";
import { useState, type ReactNode } from "react";

import { useAdminSession } from "@/components/admin/AdminSession";
import {
  ConfirmDialog,
  Notice,
  buttonClass,
  formatDateTime,
  inputClass,
  labelClass,
} from "@/components/admin/ui";
import {
  GATE_SHORT_LABELS,
  decideStagingRecord,
  describeAuditEvent,
  importStagingRecord,
  licenseStatusLabel,
  stagingStatusLabel,
  updateStagingValidation,
  type AuditEventItem,
  type GateField,
  type LicenseStatus,
  type StagingDecision,
  type StagingRecord,
  type StagingValidationUpdatePayload,
} from "@/lib/adminReview";
import { greetingName, resolveActorName } from "@/lib/auth";


export function statusBadgeClass(status: string): string {
  switch (status) {
    case "approved":
      return "bg-emerald-100 text-emerald-900";
    case "rejected":
      return "bg-red-100 text-red-900";
    case "correction_requested":
      return "bg-amber-100 text-amber-950";
    default:
      return "bg-[var(--surface-subtle)] text-[var(--ink-primary)]";
  }
}

interface ReviewDetailPanelProps {
  record: StagingRecord;
  auditEvents: AuditEventItem[];
  loadingAudit: boolean;
  onRecordUpdated: (updated: StagingRecord) => void;
  onRefreshAudit: (recordId: string) => void;
  onClose: () => void;
}

type StepId = "text" | "metadata" | "translation" | "scholar" | "license" | "final";

const STEPS: ReadonlyArray<{ id: StepId; label: string }> = [
  { id: "text", label: "Teks Arab" },
  { id: "metadata", label: "Judul & halaman" },
  { id: "translation", label: "Terjemahan" },
  { id: "scholar", label: "Isi hukum" },
  { id: "license", label: "Izin tampil" },
  { id: "final", label: "Keputusan" },
];
const QUESTION_STEPS = STEPS.length - 1;

export const MIN_LICENSE_EVIDENCE_LENGTH = 10;

const METADATA_FIELDS = [
  { key: "book_title_latin", label: "Judul kitab (huruf Latin)" },
  { key: "book_title_arabic", label: "Judul kitab (huruf Arab)", arabic: true },
  { key: "author_name", label: "Pengarang" },
  { key: "volume_number", label: "Juz / jilid", numeric: true },
  { key: "printed_page_label", label: "Halaman" },
  { key: "edition_identifier", label: "Edisi / cetakan" },
  { key: "publisher", label: "Penerbit" },
] as const;

type MetadataKey = (typeof METADATA_FIELDS)[number]["key"];

function metadataFromRecord(record: StagingRecord): Record<MetadataKey, string> {
  return {
    book_title_latin: record.book_title_latin ?? "",
    book_title_arabic: record.book_title_arabic ?? "",
    author_name: record.author_name ?? "",
    volume_number: record.volume_number != null ? String(record.volume_number) : "",
    printed_page_label: record.printed_page_label ?? "",
    edition_identifier: record.edition_identifier ?? "",
    publisher: record.publisher ?? "",
  };
}

function firstOpenStep(record: StagingRecord, canVerifyScholarly: boolean): StepId {
  if (!record.text_transcription_verified) return "text";
  if (!record.source_metadata_verified) return "metadata";
  if (!record.translation_verified) return "translation";
  if (canVerifyScholarly && !record.scholarly_attribution_verified) return "scholar";
  if (record.license_status !== "approved") return "license";
  return "final";
}

export function ReviewDetailPanel({
  record,
  auditEvents,
  loadingAudit,
  onRecordUpdated,
  onRefreshAudit,
  onClose,
}: ReviewDetailPanelProps) {
  const { auth, apiBaseUrl, actor, directory, canVerifyScholarly, handleAuthError } = useAdminSession();
  const [step, setStep] = useState<StepId>(() => firstOpenStep(record, canVerifyScholarly));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [flash, setFlash] = useState<string | null>(null);

  const [metadata, setMetadata] = useState(() => metadataFromRecord(record));
  const [translation, setTranslation] = useState(record.indonesian_translation ?? "");
  const [licenseChoice, setLicenseChoice] = useState<LicenseStatus>(
    record.license_status === "pending" ? "approved" : record.license_status,
  );
  const [licenseEvidence, setLicenseEvidence] = useState(record.license_evidence ?? "");
  const [importedPassageId, setImportedPassageId] = useState(record.imported_passage_id);

  const isImported = Boolean(importedPassageId);
  const me = actor.actor_id;
  const stepIndex = STEPS.findIndex((s) => s.id === step);

  const who = (actorId: string | null | undefined): string =>
    actorId === me ? `Anda (${greetingName(actor)})` : resolveActorName(actorId, directory);

  const goTo = (id: StepId) => {
    setStep(id);
    setError(null);
  };
  const nextStep = () => goTo(STEPS[Math.min(stepIndex + 1, STEPS.length - 1)].id);

  async function run<T>(action: () => Promise<T>, onSuccess: (result: T) => void) {
    setBusy(true);
    setError(null);
    setFlash(null);
    try {
      const result = await action();
      onSuccess(result);
      onRefreshAudit(record.id);
    } catch (err) {
      if (handleAuthError(err)) return;
      // Backend rule violations (409) come back in Indonesian: show them verbatim.
      setError(err instanceof Error ? err.message : "Terjadi kesalahan. Silakan coba lagi.");
    } finally {
      setBusy(false);
    }
  }

  const patch = (payload: StagingValidationUpdatePayload, message: string, advance = true) =>
    run(
      () => updateStagingValidation(auth, record.id, payload, apiBaseUrl),
      (updated) => {
        onRecordUpdated(updated);
        setMetadata(metadataFromRecord(updated));
        setTranslation(updated.indonesian_translation ?? "");
        setFlash(message);
        if (advance) nextStep();
      },
    );

  const decide = (decision: StagingDecision, notes: string | undefined, message: string) =>
    run(
      () => decideStagingRecord(auth, record.id, { decision, notes }, apiBaseUrl),
      (updated) => {
        onRecordUpdated(updated);
        setFlash(message);
        goTo("final");
      },
    );

  const publish = () =>
    run(
      () => importStagingRecord(auth, record.id, apiBaseUrl),
      (result) => {
        setImportedPassageId(result.passage_id);
        onRecordUpdated({
          ...record,
          imported_passage_id: result.passage_id,
          imported_at: new Date().toISOString(),
        });
        setFlash("Alhamdulillah, kutipan sudah diterbitkan ke perpustakaan publik.");
      },
    );

  const requestCorrection = (context: string, note: string) =>
    decide("correction_requested", `[${context}] ${note}`, "Permintaan perbaikan sudah dikirim.");

  const title = record.book_title_latin || record.book_title_arabic || "Kitab tanpa judul";

  return (
    <article data-testid="review-detail-panel" className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button type="button" onClick={onClose} className={buttonClass.secondary}>
          ← Kembali ke daftar
        </button>
        <span
          data-testid="detail-staging-status"
          className={`rounded-full px-3 py-1 text-base font-semibold ${statusBadgeClass(record.staging_status)}`}
        >
          {stagingStatusLabel(record.staging_status)}
        </span>
      </div>

      <header className="space-y-1 rounded-2xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-5">
        <h2 className="text-2xl font-bold">Periksa Kutipan</h2>
        <p className="text-lg">
          📖 {title}
          {record.author_name ? ` · ${record.author_name}` : ""}
          {record.volume_number ? ` · Juz ${record.volume_number}` : ""}
          {record.printed_page_label ? ` · Hal. ${record.printed_page_label}` : ""}
        </p>
        {step !== "final" ? (
          <p className="text-base font-semibold text-[var(--accent-primary)]" data-testid="wizard-progress">
            Langkah {stepIndex + 1} dari {QUESTION_STEPS}
          </p>
        ) : (
          <p className="text-base font-semibold text-[var(--accent-primary)]" data-testid="wizard-progress">
            Keputusan akhir
          </p>
        )}
        <nav aria-label="Langkah pemeriksaan" className="flex flex-wrap gap-2 pt-2">
          {STEPS.map((s, index) => (
            <button
              key={s.id}
              type="button"
              onClick={() => goTo(s.id)}
              aria-current={s.id === step ? "step" : undefined}
              className={`min-h-11 rounded-full border-2 px-3 text-sm font-semibold ${
                s.id === step
                  ? "border-[var(--accent-primary)] bg-[var(--accent-primary)] text-[var(--on-accent)]"
                  : "border-[var(--surface-border)] bg-[var(--surface-card)]"
              }`}
            >
              {s.id === "final" ? s.label : `${index + 1}. ${s.label}`}
            </button>
          ))}
        </nav>
      </header>

      {record.correction_notes ? (
        <Notice tone="warning">Catatan perbaikan sebelumnya: {record.correction_notes}</Notice>
      ) : null}
      {record.validation_errors_json && record.validation_errors_json.length > 0 ? (
        <Notice tone="warning">
          Masalah yang ditemukan sistem:
          <ul className="list-disc ps-5">
            {record.validation_errors_json.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </Notice>
      ) : null}
      {isImported ? (
        <Notice tone="info">
          Kutipan ini sudah diterbitkan, jadi tidak bisa diubah lagi.{" "}
          <Link href={`/references/${importedPassageId}`} className="font-semibold underline" data-testid="living-reference-link">
            Lihat di halaman rujukan
          </Link>
        </Notice>
      ) : null}
      {flash ? <Notice tone="success">{flash}</Notice> : null}
      {error ? (
        <Notice tone="error" testId="wizard-error">
          {error}
        </Notice>
      ) : null}

      <section className="space-y-5 rounded-2xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-5">
        {step === "text" ? (
          <TextStep record={record} me={me} who={who} busy={busy || isImported} onYes={() => patch({ text_transcription_verified: true }, "✔ Teks Arab ditandai sama persis.")} onDifferent={(note) => requestCorrection("Teks Arab", note)} onNext={nextStep} />
        ) : null}

        {step === "metadata" ? (
          <MetadataStep
            record={record}
            values={metadata}
            onChange={(key, value) => setMetadata((prev) => ({ ...prev, [key]: value }))}
            who={who}
            busy={busy || isImported}
            onYes={() => {
              const payload: StagingValidationUpdatePayload = { source_metadata_verified: true };
              const original = metadataFromRecord(record);
              (Object.keys(metadata) as MetadataKey[]).forEach((key) => {
                if (metadata[key] === original[key]) return;
                const raw = metadata[key].trim();
                if (key === "volume_number") {
                  payload.volume_number = raw ? Number.parseInt(raw, 10) || null : null;
                } else {
                  payload[key] = raw || null;
                }
              });
              void patch(payload, "✔ Judul, pengarang & halaman ditandai benar.");
            }}
            onDifferent={(note) => requestCorrection("Judul, pengarang & halaman", note)}
            onNext={nextStep}
          />
        ) : null}

        {step === "translation" ? (
          <TranslationStep
            record={record}
            value={translation}
            onChange={setTranslation}
            who={who}
            busy={busy || isImported}
            onYes={() => {
              const payload: StagingValidationUpdatePayload = { translation_verified: true };
              if (translation !== (record.indonesian_translation ?? "")) {
                payload.indonesian_translation = translation.trim() || null;
              }
              void patch(payload, "✔ Terjemahan ditandai benar.");
            }}
            onDifferent={(note) => requestCorrection("Terjemahan", note)}
            onNext={nextStep}
          />
        ) : null}

        {step === "scholar" ? (
          <ScholarStep
            record={record}
            me={me}
            who={who}
            canVerify={canVerifyScholarly}
            busy={busy || isImported}
            onYes={() => patch({ scholarly_attribution_verified: true }, "✔ Isi hukum & penisbatan ditandai benar.")}
            onDifferent={(note) => requestCorrection("Isi hukum & penisbatan", note)}
            onNext={nextStep}
          />
        ) : null}

        {step === "license" ? (
          <LicenseStep
            record={record}
            choice={licenseChoice}
            onChoice={setLicenseChoice}
            evidence={licenseEvidence}
            onEvidence={setLicenseEvidence}
            busy={busy || isImported}
            onSave={() =>
              patch(
                { license_status: licenseChoice, license_evidence: licenseEvidence.trim() },
                "Keputusan izin tampil sudah disimpan.",
              )
            }
            onNext={nextStep}
          />
        ) : null}

        {step === "final" ? (
          <FinalStep
            record={record}
            me={me}
            who={who}
            busy={busy}
            isImported={isImported}
            onApprove={() => decide("approved", undefined, "Kutipan disetujui untuk diterbitkan.")}
            onCorrection={(note) => decide("correction_requested", note, "Permintaan perbaikan sudah dikirim.")}
            onReject={(note) => decide("rejected", note || undefined, "Kutipan ditolak.")}
            onPublish={publish}
          />
        ) : null}
      </section>

      <AuditHistory events={auditEvents} loading={loadingAudit} who={who} />
    </article>
  );
}

/* ------------------------------------------------------------------ */

function Question({ children }: { children: ReactNode }) {
  return <h3 className="text-xl font-bold leading-snug text-[var(--ink-primary)] sm:text-2xl">{children}</h3>;
}

function CheckedBy({ gate, by, who }: { gate: GateField; by: string | null | undefined; who: (id: string | null | undefined) => string }) {
  return (
    <p className="text-base font-semibold text-emerald-800" data-testid={`checked-${gate}`}>
      ✔ {GATE_SHORT_LABELS[gate]} diperiksa oleh {by ? who(by) : "reviewer"}
    </p>
  );
}

/** "✅ Ya" / "❌ Ada yang beda" pair; "Ada yang beda" reveals a note box that sends Minta Perbaikan. */
function YesNo({
  yesLabel,
  onYes,
  onDifferent,
  busy,
  yesDisabled = false,
}: {
  yesLabel: string;
  onYes: () => void;
  onDifferent: (note: string) => void;
  busy: boolean;
  yesDisabled?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [note, setNote] = useState("");
  return (
    <div className="space-y-3">
      <div className="flex flex-col gap-3 sm:flex-row">
        <button type="button" onClick={onYes} disabled={busy || yesDisabled} className={`${buttonClass.primary} text-lg`}>
          ✅ {yesLabel}
        </button>
        <button type="button" onClick={() => setOpen(true)} disabled={busy} className={`${buttonClass.secondary} text-lg`}>
          ❌ Ada yang beda
        </button>
      </div>
      {open ? (
        <DifferenceNote
          note={note}
          onNote={setNote}
          busy={busy}
          onSend={() => onDifferent(note.trim())}
          onCancel={() => setOpen(false)}
        />
      ) : null}
    </div>
  );
}

function DifferenceNote({
  note,
  onNote,
  busy,
  onSend,
  onCancel,
  sendLabel = "Minta Perbaikan",
  required = true,
}: {
  note: string;
  onNote: (value: string) => void;
  busy: boolean;
  onSend: () => void;
  onCancel: () => void;
  sendLabel?: string;
  required?: boolean;
}) {
  return (
    <div className="space-y-3 rounded-xl bg-amber-50 p-4">
      <label htmlFor="difference-note" className={labelClass}>
        Apa yang beda? Tulis singkat supaya mudah diperbaiki.
      </label>
      <textarea
        id="difference-note"
        rows={3}
        value={note}
        onChange={(event) => onNote(event.target.value)}
        placeholder="Contoh: Di baris kedua ada kata yang kurang."
        className={inputClass}
      />
      <div className="flex flex-col gap-3 sm:flex-row">
        <button
          type="button"
          onClick={onSend}
          disabled={busy || (required && !note.trim())}
          className={buttonClass.warning}
        >
          {sendLabel}
        </button>
        <button type="button" onClick={onCancel} className={buttonClass.secondary}>
          Batal
        </button>
      </div>
    </div>
  );
}

function NextButton({ onNext }: { onNext: () => void }) {
  return (
    <button type="button" onClick={onNext} className={buttonClass.secondary}>
      Lanjut →
    </button>
  );
}

function TextStep({
  record,
  me,
  who,
  busy,
  onYes,
  onDifferent,
  onNext,
}: {
  record: StagingRecord;
  me: string;
  who: (id: string | null | undefined) => string;
  busy: boolean;
  onYes: () => void;
  onDifferent: (note: string) => void;
  onNext: () => void;
}) {
  const iCheckedScholarly =
    record.scholarly_attribution_verified && record.scholarly_attribution_verified_by === me;
  return (
    <div className="space-y-5" data-testid="step-text">
      <div className="space-y-3 rounded-xl bg-[var(--surface-paper)] p-4">
        <p
          data-testid="detail-arabic-text"
          lang="ar"
          dir="rtl"
          className="font-arabic text-[1.75rem] leading-[2.4] text-[var(--ink-primary)]"
        >
          {record.original_arabic_text}
        </p>
        <p className="text-sm text-[var(--ink-secondary)]" data-testid="immutable-arabic-badge">
          Teks Arab asli dari sumber — tidak bisa diubah di sini.
        </p>
        {record.external_source_url ? (
          <a
            href={record.external_source_url}
            target="_blank"
            rel="noopener noreferrer"
            className={buttonClass.secondary}
            data-testid="open-shamela-link"
          >
            🔍 Buka di Syamilah
          </a>
        ) : (
          <p className="text-sm text-[var(--ink-secondary)]">Tautan ke Syamilah tidak tersedia untuk kutipan ini.</p>
        )}
      </div>
      <Question>Apakah teks Arab ini SAMA PERSIS dengan kitab aslinya?</Question>
      {record.text_transcription_verified ? (
        <div className="space-y-3">
          <CheckedBy gate="text_transcription_verified" by={record.text_transcription_verified_by} who={who} />
          <NextButton onNext={onNext} />
        </div>
      ) : (
        <>
          {iCheckedScholarly ? (
            <Notice tone="info">
              Aturan dua orang: Anda sudah memeriksa isi hukum kutipan ini, jadi teks Arabnya harus
              diperiksa orang lain.
            </Notice>
          ) : null}
          <YesNo yesLabel="Ya, sama" onYes={onYes} onDifferent={onDifferent} busy={busy} yesDisabled={iCheckedScholarly} />
        </>
      )}
    </div>
  );
}

function MetadataStep({
  record,
  values,
  onChange,
  who,
  busy,
  onYes,
  onDifferent,
  onNext,
}: {
  record: StagingRecord;
  values: Record<MetadataKey, string>;
  onChange: (key: MetadataKey, value: string) => void;
  who: (id: string | null | undefined) => string;
  busy: boolean;
  onYes: () => void;
  onDifferent: (note: string) => void;
  onNext: () => void;
}) {
  const original = metadataFromRecord(record);
  const edited = (Object.keys(values) as MetadataKey[]).some((key) => values[key] !== original[key]);
  return (
    <div className="space-y-5" data-testid="step-metadata">
      <Question>Judul, pengarang & halaman sudah benar?</Question>
      <p className="text-base text-[var(--ink-secondary)]">
        Cocokkan dengan kitab aslinya. Jika ada yang salah dan Anda tahu yang benar, langsung perbaiki di
        kotak ini.
      </p>
      <div className="grid gap-4 sm:grid-cols-2">
        {METADATA_FIELDS.map((field) => (
          <div key={field.key} className="space-y-1">
            <label htmlFor={`meta-${field.key}`} className={labelClass}>
              {field.label}
            </label>
            <input
              id={`meta-${field.key}`}
              type="text"
              inputMode={"numeric" in field && field.numeric ? "numeric" : undefined}
              lang={"arabic" in field && field.arabic ? "ar" : undefined}
              dir={"arabic" in field && field.arabic ? "rtl" : undefined}
              value={values[field.key]}
              onChange={(event) => onChange(field.key, event.target.value)}
              className={`${inputClass} ${"arabic" in field && field.arabic ? "font-arabic text-xl" : ""}`}
            />
          </div>
        ))}
      </div>
      {edited ? (
        <Notice tone="warning">
          Anda mengubah data kitab. Setelah disimpan, centang &quot;Judul, pengarang & halaman&quot;
          tercatat atas nama Anda (centang lama dibatalkan).
        </Notice>
      ) : null}
      {record.source_metadata_verified && !edited ? (
        <div className="space-y-3">
          <CheckedBy gate="source_metadata_verified" by={record.source_metadata_verified_by} who={who} />
          <NextButton onNext={onNext} />
        </div>
      ) : (
        <YesNo
          yesLabel={edited ? "Simpan perbaikan & tandai benar" : "Ya, sudah benar"}
          onYes={onYes}
          onDifferent={onDifferent}
          busy={busy}
        />
      )}
    </div>
  );
}

function TranslationStep({
  record,
  value,
  onChange,
  who,
  busy,
  onYes,
  onDifferent,
  onNext,
}: {
  record: StagingRecord;
  value: string;
  onChange: (value: string) => void;
  who: (id: string | null | undefined) => string;
  busy: boolean;
  onYes: () => void;
  onDifferent: (note: string) => void;
  onNext: () => void;
}) {
  const edited = value !== (record.indonesian_translation ?? "");
  return (
    <div className="space-y-5" data-testid="step-translation">
      <p lang="ar" dir="rtl" className="font-arabic text-2xl leading-loose">
        {record.original_arabic_text}
      </p>
      <Question>Terjemahan sudah benar?</Question>
      <label htmlFor="wizard-translation" className={labelClass}>
        Terjemahan bahasa Indonesia
      </label>
      <textarea
        id="wizard-translation"
        rows={6}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className={`${inputClass} text-lg leading-relaxed`}
      />
      {edited ? (
        <Notice tone="warning">
          Jika terjemahan diubah, centang &quot;Terjemahan&quot; dan &quot;Isi hukum & penisbatan&quot;
          harus diperiksa ulang.
        </Notice>
      ) : null}
      {record.translation_verified && !edited ? (
        <div className="space-y-3">
          <CheckedBy gate="translation_verified" by={record.translation_verified_by} who={who} />
          <NextButton onNext={onNext} />
        </div>
      ) : (
        <YesNo
          yesLabel={edited ? "Simpan terjemahan & tandai benar" : "Ya, sudah benar"}
          onYes={onYes}
          onDifferent={onDifferent}
          busy={busy || !value.trim()}
        />
      )}
    </div>
  );
}

function ScholarStep({
  record,
  me,
  who,
  canVerify,
  busy,
  onYes,
  onDifferent,
  onNext,
}: {
  record: StagingRecord;
  me: string;
  who: (id: string | null | undefined) => string;
  canVerify: boolean;
  busy: boolean;
  onYes: () => void;
  onDifferent: (note: string) => void;
  onNext: () => void;
}) {
  const iCheckedText = record.text_transcription_verified && record.text_transcription_verified_by === me;
  return (
    <div className="space-y-5" data-testid="step-scholar">
      <Question>Isi hukum & penisbatan sudah benar?</Question>
      <p className="text-base text-[var(--ink-secondary)]">
        Apakah pendapat ini memang pendapat pengarang/madzhab yang disebut, tidak terpotong dari
        konteksnya, dan terjemahannya tidak mengubah hukum?
      </p>
      {record.scholarly_attribution_verified ? (
        <div className="space-y-3">
          <CheckedBy gate="scholarly_attribution_verified" by={record.scholarly_attribution_verified_by} who={who} />
          <NextButton onNext={onNext} />
        </div>
      ) : !canVerify ? (
        <div className="space-y-3">
          <Notice tone="info" testId="scholar-only-notice">
            Langkah ini dikerjakan reviewer ilmiah (kyai/ustadz). Anda bisa lanjut ke langkah berikutnya.
          </Notice>
          <NextButton onNext={onNext} />
        </div>
      ) : (
        <>
          {iCheckedText ? (
            <Notice tone="info" testId="four-eyes-scholar-notice">
              Aturan dua orang: Anda sudah memeriksa teks Arab kutipan ini, jadi isi hukumnya harus
              diperiksa reviewer ilmiah lain.
            </Notice>
          ) : null}
          <YesNo yesLabel="Ya, sudah benar" onYes={onYes} onDifferent={onDifferent} busy={busy} yesDisabled={iCheckedText} />
        </>
      )}
    </div>
  );
}

const LICENSE_CHOICES: ReadonlyArray<{ id: LicenseStatus; label: string; meaning: string }> = [
  {
    id: "approved",
    label: "Ya, boleh",
    meaning: "Teks lengkap kutipan boleh dibaca masyarakat (kitab bebas hak cipta atau sudah ada izin).",
  },
  {
    id: "restricted",
    label: "Dibatasi",
    meaning: "Hanya judul, pengarang dan halaman yang tampil; teks lengkapnya tidak.",
  },
  { id: "rejected", label: "Tidak boleh", meaning: "Kutipan tidak boleh dipakai sama sekali." },
];

function LicenseStep({
  record,
  choice,
  onChoice,
  evidence,
  onEvidence,
  busy,
  onSave,
  onNext,
}: {
  record: StagingRecord;
  choice: LicenseStatus;
  onChoice: (value: LicenseStatus) => void;
  evidence: string;
  onEvidence: (value: string) => void;
  busy: boolean;
  onSave: () => void;
  onNext: () => void;
}) {
  const evidenceOk = evidence.trim().length >= MIN_LICENSE_EVIDENCE_LENGTH;
  return (
    <div className="space-y-5" data-testid="step-license">
      <Question>Boleh ditampilkan ke publik?</Question>
      <p className="text-base">
        Status sekarang: <strong>{licenseStatusLabel(record.license_status)}</strong>
      </p>
      <fieldset className="space-y-2">
        <legend className="sr-only">Pilih izin tampil</legend>
        {LICENSE_CHOICES.map((option) => (
          <label
            key={option.id}
            className={`flex min-h-12 cursor-pointer items-start gap-3 rounded-xl border-2 p-3 ${
              choice === option.id ? "border-[var(--accent-primary)] bg-[var(--accent-subtle)]" : "border-[var(--surface-border)]"
            }`}
          >
            <input
              type="radio"
              name="license-choice"
              value={option.id}
              checked={choice === option.id}
              onChange={() => onChoice(option.id)}
              className="mt-1 h-5 w-5"
            />
            <span>
              <span className="block text-base font-semibold">{option.label}</span>
              <span className="block text-sm text-[var(--ink-secondary)]">{option.meaning}</span>
            </span>
          </label>
        ))}
      </fieldset>
      <div className="space-y-1">
        <label htmlFor="license-evidence" className={labelClass}>
          Bukti atau alasan (wajib, minimal {MIN_LICENSE_EVIDENCE_LENGTH} huruf)
        </label>
        <textarea
          id="license-evidence"
          rows={3}
          value={evidence}
          onChange={(event) => onEvidence(event.target.value)}
          placeholder="Contoh: Pengarang wafat 974 H; kitab klasik bebas hak cipta."
          className={inputClass}
        />
      </div>
      <div className="flex flex-col gap-3 sm:flex-row">
        <button type="button" onClick={onSave} disabled={busy || !evidenceOk} className={buttonClass.primary}>
          Simpan keputusan izin
        </button>
        <NextButton onNext={onNext} />
      </div>
    </div>
  );
}

function FinalStep({
  record,
  me,
  who,
  busy,
  isImported,
  onApprove,
  onCorrection,
  onReject,
  onPublish,
}: {
  record: StagingRecord;
  me: string;
  who: (id: string | null | undefined) => string;
  busy: boolean;
  isImported: boolean;
  onApprove: () => void;
  onCorrection: (note: string) => void;
  onReject: (note: string) => void;
  onPublish: () => void;
}) {
  const [mode, setMode] = useState<"none" | "correction" | "reject">("none");
  const [note, setNote] = useState("");
  const [confirmApprove, setConfirmApprove] = useState(false);

  const gates: ReadonlyArray<{ gate: GateField; done: boolean; by: string | null | undefined }> = [
    { gate: "text_transcription_verified", done: record.text_transcription_verified, by: record.text_transcription_verified_by },
    { gate: "source_metadata_verified", done: record.source_metadata_verified, by: record.source_metadata_verified_by },
    { gate: "translation_verified", done: record.translation_verified, by: record.translation_verified_by },
    {
      gate: "scholarly_attribution_verified",
      done: record.scholarly_attribution_verified,
      by: record.scholarly_attribution_verified_by,
    },
  ];

  const blockers: string[] = [];
  if (!record.text_transcription_verified) blockers.push("Teks Arab belum diperiksa.");
  if (!record.source_metadata_verified) blockers.push("Judul, pengarang & halaman belum diperiksa.");
  if (record.license_status !== "approved") blockers.push("Izin tampil ke publik belum disetujui.");
  const iCheckedText = Boolean(record.text_transcription_verified_by) && record.text_transcription_verified_by === me;
  if (iCheckedText) {
    blockers.push(
      "Aturan dua orang: Anda sudah memeriksa teks Arab kutipan ini, jadi persetujuan penerbitan harus dilakukan reviewer lain.",
    );
  }

  const decided = record.staging_status === "approved";

  return (
    <div className="space-y-5" data-testid="step-final">
      <Question>Ringkasan pemeriksaan</Question>
      <ul className="space-y-2 text-base" data-testid="check-summary">
        {gates.map(({ gate, done, by }) => (
          <li key={gate} className={done ? "font-semibold text-emerald-800" : "text-[var(--ink-secondary)]"}>
            {done
              ? `✔ ${GATE_SHORT_LABELS[gate]} diperiksa oleh ${by ? who(by) : "reviewer"}`
              : `○ ${GATE_SHORT_LABELS[gate]} belum diperiksa`}
          </li>
        ))}
        <li className={record.license_status === "approved" ? "font-semibold text-emerald-800" : "text-[var(--ink-secondary)]"}>
          {record.license_status === "approved" ? "✔" : "○"} Izin tampil: {licenseStatusLabel(record.license_status)}
        </li>
        {record.approved_by ? (
          <li className="font-semibold text-emerald-800">✔ Disetujui oleh {who(record.approved_by)}</li>
        ) : null}
      </ul>

      {!record.scholarly_attribution_verified && !decided ? (
        <Notice tone="info">
          Isi hukum & penisbatan belum diperiksa reviewer ilmiah (kyai/ustadz). Sebaiknya tunggu
          pemeriksaan beliau sebelum menyetujui.
        </Notice>
      ) : null}

      {isImported ? null : decided ? (
        <div className="space-y-3">
          <Notice tone="success">Kutipan sudah disetujui. Langkah terakhir: terbitkan ke perpustakaan publik.</Notice>
          <button type="button" onClick={onPublish} disabled={busy} className={`${buttonClass.primary} text-lg`}>
            {busy ? "Menerbitkan..." : "Terbitkan ke perpustakaan publik"}
          </button>
        </div>
      ) : (
        <>
          {blockers.length > 0 ? (
            <Notice tone="warning" testId="approve-blockers">
              <p className="font-semibold">Belum bisa disetujui oleh Anda:</p>
              <ul className="list-disc ps-5">
                {blockers.map((b) => (
                  <li key={b}>{b}</li>
                ))}
              </ul>
            </Notice>
          ) : null}
          <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap">
            <button
              type="button"
              onClick={() => setConfirmApprove(true)}
              disabled={busy || blockers.length > 0}
              className={`${buttonClass.primary} text-lg`}
            >
              Setujui untuk diterbitkan
            </button>
            <button type="button" onClick={() => setMode("correction")} disabled={busy} className={`${buttonClass.warning} text-lg`}>
              Minta Perbaikan
            </button>
            <button type="button" onClick={() => setMode("reject")} disabled={busy} className={`${buttonClass.danger} text-lg`}>
              Tolak
            </button>
          </div>
          {mode === "correction" ? (
            <DifferenceNote
              note={note}
              onNote={setNote}
              busy={busy}
              onSend={() => onCorrection(note.trim())}
              onCancel={() => setMode("none")}
            />
          ) : null}
          {mode === "reject" ? (
            <DifferenceNote
              note={note}
              onNote={setNote}
              busy={busy}
              sendLabel="Ya, tolak kutipan ini"
              required={false}
              onSend={() => onReject(note.trim())}
              onCancel={() => setMode("none")}
            />
          ) : null}
        </>
      )}

      <ConfirmDialog
        open={confirmApprove}
        title="Setujui untuk diterbitkan?"
        confirmLabel="Ya, setujui"
        busy={busy}
        onCancel={() => setConfirmApprove(false)}
        onConfirm={() => {
          setConfirmApprove(false);
          onApprove();
        }}
      >
        <p>Dengan menyetujui, Anda menyatakan kutipan ini sudah diperiksa dan layak dibaca masyarakat.</p>
      </ConfirmDialog>
    </div>
  );
}

function AuditHistory({
  events,
  loading,
  who,
}: {
  events: AuditEventItem[];
  loading: boolean;
  who: (id: string | null | undefined) => string;
}) {
  return (
    <section
      aria-labelledby="audit-heading"
      className="space-y-3 rounded-2xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-5"
    >
      <h2 id="audit-heading" className="text-xl font-bold">
        Riwayat pemeriksaan
      </h2>
      {loading ? (
        <p className="text-base text-[var(--ink-secondary)]">Memuat riwayat...</p>
      ) : events.length === 0 ? (
        <p className="text-base text-[var(--ink-secondary)]">Belum ada riwayat.</p>
      ) : (
        <ol className="space-y-3" data-testid="audit-history-list">
          {events.map((event) => {
            const { sentence, details } = describeAuditEvent(event);
            return (
              <li key={event.id} className="border-s-4 border-[var(--accent-primary)] ps-3">
                <p className="text-base font-semibold">{sentence}</p>
                <p className="text-sm text-[var(--ink-secondary)]">
                  {formatDateTime(event.created_at)}
                  {event.actor_id ? ` · oleh ${who(event.actor_id)}` : ""}
                </p>
                {details.map((detail) => (
                  <p key={detail} className="text-base">
                    {detail}
                  </p>
                ))}
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}
