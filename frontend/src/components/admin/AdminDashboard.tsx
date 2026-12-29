"use client";

import Link from "next/link";
import { useState } from "react";

import {
  fetchAcquisitionJobs,
  fetchAcquisitionStatus,
  fetchAdminMetrics,
  fetchAdminStats,
  fetchCoverage,
  fetchLlmModels,
  fetchLlmUsage,
  fetchQuarantine,
  formatCostUsd,
  pauseAcquisition,
  resumeAcquisition,
  runAcquisitionNow,
  triggerEmbeddingSync,
  type AcquisitionRunResult,
  type AcquisitionStatus,
  type CoverageStatus,
  type CoverageSubject,
  type EmbeddingSyncResponse,
  type LlmModelsResponse,
} from "@/lib/adminOps";
import { isFeatureUnavailable, FEATURE_UNAVAILABLE_MESSAGE } from "@/lib/adminReview";
import { fetchSystemHealth } from "@/lib/api";
import { resolveActorName } from "@/lib/auth";

import { useAdminSession } from "./AdminSession";
import { LicenseBooksCard } from "./LicenseBooksCard";
import { ResourceState } from "./ResourceState";
import {
  Card,
  ConfirmDialog,
  Notice,
  buttonClass,
  formatDateTime,
  formatNumber,
  inputClass,
  labelClass,
} from "./ui";
import { useAdminResource, type AdminResource } from "./useAdminResource";

const MAX_MANUAL_ROUNDS = 5;

const STOP_REASON_LABELS: Record<string, string> = {
  done: "antrean sudah habis untuk saat ini",
  quota: "kuota harian sudah terpakai (lanjut besok otomatis)",
  paused: "pengambilan sedang dijeda",
  time_budget: "batas waktu satu putaran (akan dilanjutkan jadwal berikutnya)",
  max_jobs: "batas tugas satu putaran (akan dilanjutkan jadwal berikutnya)",
};

export function AdminDashboard() {
  const status = useAdminResource(fetchAcquisitionStatus);

  return (
    <div className="space-y-6" data-testid="owner-dashboard">
      <AcquisitionControlCard status={status} />
      <CountTiles status={status} />
      <CoverageCard />
      <LicenseBooksCard onDecided={() => void status.reload()} />
      <QuarantineCard />
      <FailedJobsCard />
      <LlmUsageCard />
      <HealthCard />
      <TechnicalTools />
    </div>
  );
}

/* ------------------------- Pause / resume / run ------------------------ */

const LICENSE_POLICY_TEXT: Record<string, string> = {
  manual: "Setiap kitab baru menunggu keputusan lisensi dari admin sebelum teks lengkapnya tampil.",
  classical_public_domain:
    "Kitab klasik yang pengarangnya sudah lama wafat otomatis dianggap bebas hak cipta (domain publik).",
};

function AcquisitionControlCard({ status }: { status: AdminResource<AcquisitionStatus> }) {
  const { auth, apiBaseUrl, isAdmin, directory, handleAuthError } = useAdminSession();
  const [dialog, setDialog] = useState<"pause" | "resume" | null>(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const [runResult, setRunResult] = useState<AcquisitionRunResult | null>(null);
  const [runRound, setRunRound] = useState(0);

  const confirmToggle = async () => {
    setBusy(true);
    setError(null);
    try {
      const updated =
        dialog === "pause"
          ? await pauseAcquisition(auth, reason.trim(), apiBaseUrl)
          : await resumeAcquisition(auth, apiBaseUrl);
      status.setData(updated);
      setDialog(null);
      setReason("");
    } catch (err) {
      if (handleAuthError(err)) return;
      setError(isFeatureUnavailable(err) ? FEATURE_UNAVAILABLE_MESSAGE : (err as Error).message);
      setDialog(null);
    } finally {
      setBusy(false);
    }
  };

  const runNow = async () => {
    setRunning(true);
    setError(null);
    setRunResult(null);
    setRunRound(0);
    const total: AcquisitionRunResult = {
      processed: 0,
      succeeded: 0,
      failed: 0,
      skipped: 0,
      stopped_reason: null,
      duration_ms: 0,
    };
    try {
      // Chain a few bounded server runs while the backend reports more queued work,
      // so one press does a meaningful amount instead of needing repeated clicks.
      for (let round = 1; round <= MAX_MANUAL_ROUNDS; round += 1) {
        setRunRound(round);
        const result = await runAcquisitionNow(auth, 20, apiBaseUrl);
        total.processed += result.processed;
        total.succeeded += result.succeeded;
        total.failed += result.failed;
        total.skipped += result.skipped;
        total.duration_ms += result.duration_ms;
        total.stopped_reason = result.stopped_reason;
        total.more_work = result.more_work;
        setRunResult({ ...total });
        if (!result.more_work) break;
      }
      void status.reload();
    } catch (err) {
      if (handleAuthError(err)) return;
      setError(isFeatureUnavailable(err) ? FEATURE_UNAVAILABLE_MESSAGE : (err as Error).message);
    } finally {
      setRunning(false);
    }
  };

  return (
    <Card
      title="Pengambilan kitab otomatis"
      description="Sistem mencari dan mengambil kitab dari Maktabah Syamilah secara bertahap. Semua kutipan tetap harus diperiksa manusia sebelum tampil."
      testId="acquisition-control"
    >
      <ResourceState resource={status} testId="acquisition-status">
        {(data) => (
          <div className="space-y-4">
            <div className="flex flex-col gap-4 rounded-xl bg-[var(--surface-subtle)] p-4 sm:flex-row sm:items-center sm:justify-between">
              <div className="space-y-1">
                <p className="text-lg font-bold" data-testid="acquisition-state">
                  {data.paused ? "⏸ Sedang dihentikan" : "▶ Sedang berjalan"}
                </p>
                {data.paused ? (
                  <p className="text-base text-[var(--ink-secondary)]">
                    Alasan: {data.paused_reason || "-"}
                    {data.paused_by ? ` · oleh ${resolveActorName(data.paused_by, directory)}` : ""}
                    {data.paused_at ? ` · ${formatDateTime(data.paused_at)}` : ""}
                  </p>
                ) : null}
                <p className="text-base text-[var(--ink-secondary)]">
                  Terakhir berjalan: {formatDateTime(data.last_run_at)}
                </p>
              </div>
              <button
                type="button"
                role="switch"
                aria-checked={!data.paused}
                aria-label="Pengambilan otomatis"
                disabled={!isAdmin}
                onClick={() => setDialog(data.paused ? "resume" : "pause")}
                className={`${data.paused ? buttonClass.primary : buttonClass.warning} text-lg`}
              >
                {data.paused ? "▶ Lanjutkan pengambilan otomatis" : "⏸ Hentikan pengambilan otomatis"}
              </button>
            </div>
            {!isAdmin ? (
              <p className="text-base text-[var(--ink-secondary)]">
                Hanya admin yang dapat menghentikan atau melanjutkan pengambilan otomatis.
              </p>
            ) : null}

            <p className="text-base text-[var(--ink-secondary)]">
              Aturan lisensi: {LICENSE_POLICY_TEXT[data.license_policy] ?? data.license_policy}
            </p>

            <dl className="grid grid-cols-2 gap-3 sm:grid-cols-5" aria-label="Antrean tugas">
              {(
                [
                  ["Menunggu", data.jobs.queued],
                  ["Sedang dikerjakan", data.jobs.running],
                  ["Berhasil", data.jobs.succeeded],
                  ["Gagal", data.jobs.failed],
                  ["Dilewati", data.jobs.skipped],
                ] as const
              ).map(([label, value]) => (
                <div key={label} className="rounded-xl border border-[var(--surface-border)] p-3">
                  <dt className="text-sm text-[var(--ink-secondary)]">{label}</dt>
                  <dd className="text-xl font-bold">{formatNumber(value)}</dd>
                </div>
              ))}
            </dl>

            {data.budgets.length > 0 ? (
              <div className="space-y-2">
                <h3 className="text-base font-bold">Jatah harian</h3>
                <ul className="space-y-2">
                  {data.budgets.map((budget) => {
                    const pct =
                      budget.daily_limit > 0
                        ? Math.min(100, Math.round((budget.used_today / budget.daily_limit) * 100))
                        : 0;
                    return (
                      <li key={`${budget.connector}-${budget.kind}`} className="space-y-1">
                        <p className="text-base">
                          {budget.kind === "mcp_calls"
                            ? `Permintaan ke ${budget.connector}`
                            : `Pembuatan indeks makna (${budget.connector})`}
                          : {formatNumber(budget.used_today)} dari {formatNumber(budget.daily_limit)}
                        </p>
                        <div
                          role="progressbar"
                          aria-valuenow={pct}
                          aria-valuemin={0}
                          aria-valuemax={100}
                          aria-label={`Pemakaian jatah ${budget.connector}`}
                          className="h-3 w-full overflow-hidden rounded-full bg-[var(--surface-subtle)]"
                        >
                          <div
                            className={`h-full ${pct >= 90 ? "bg-red-600" : pct >= 70 ? "bg-amber-500" : "bg-emerald-600"}`}
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                      </li>
                    );
                  })}
                </ul>
              </div>
            ) : null}

            {isAdmin ? (
              <div className="space-y-2">
                <button
                  type="button"
                  onClick={runNow}
                  disabled={running}
                  className={buttonClass.secondary}
                >
                  {running
                    ? `Sedang berjalan... (putaran ${runRound} dari ${MAX_MANUAL_ROUNDS})`
                    : "Jalankan sekarang"}
                </button>
                <p className="text-sm text-[var(--ink-secondary)]">
                  Biasanya tidak perlu: pengambilan berjalan sendiri tiap 30 menit. Tombol ini
                  menjalankan hingga {MAX_MANUAL_ROUNDS} putaran sekaligus tanpa menunggu jadwal.
                </p>
              </div>
            ) : null}

            {runResult ? (
              <Notice tone={runResult.failed > 0 ? "warning" : "success"} testId="acquisition-run-result">
                Selesai: {runResult.processed} tugas diproses — {runResult.succeeded} berhasil,{" "}
                {runResult.failed} gagal, {runResult.skipped} dilewati.
                {runResult.stopped_reason
                  ? ` Berhenti karena: ${STOP_REASON_LABELS[runResult.stopped_reason] ?? runResult.stopped_reason}.`
                  : ""}
              </Notice>
            ) : null}
          </div>
        )}
      </ResourceState>
      {error ? (
        <div className="mt-3">
          <Notice tone="error">{error}</Notice>
        </div>
      ) : null}

      <ConfirmDialog
        open={dialog === "pause"}
        title="Hentikan pengambilan otomatis?"
        confirmLabel="Ya, hentikan"
        confirmTone="warning"
        confirmDisabled={reason.trim().length === 0}
        busy={busy}
        onConfirm={confirmToggle}
        onCancel={() => setDialog(null)}
        testId="pause-dialog"
      >
        <p>
          Sistem tidak akan mengambil kitab baru sampai dilanjutkan lagi. Kutipan yang sudah ada tetap
          aman dan tetap bisa diperiksa.
        </p>
        <label htmlFor="pause-reason" className={labelClass}>
          Alasan menghentikan (wajib)
        </label>
        <textarea
          id="pause-reason"
          rows={3}
          value={reason}
          onChange={(event) => setReason(event.target.value)}
          className={inputClass}
        />
      </ConfirmDialog>
      <ConfirmDialog
        open={dialog === "resume"}
        title="Lanjutkan pengambilan otomatis?"
        confirmLabel="Ya, lanjutkan"
        busy={busy}
        onConfirm={confirmToggle}
        onCancel={() => setDialog(null)}
        testId="resume-dialog"
      >
        <p>Sistem akan kembali mengambil kitab sesuai jadwal dan jatah harian.</p>
      </ConfirmDialog>
    </Card>
  );
}

/* ------------------------------ Count tiles ---------------------------- */

const TILES: ReadonlyArray<{
  key: keyof AcquisitionStatus["counts"];
  label: string;
  hint: string;
}> = [
  { key: "discovered_books", label: "Kitab ditemukan", hint: "Kitab yang sudah dikenali sistem" },
  { key: "acquired_books", label: "Kitab diambil", hint: "Isinya sudah diunduh" },
  { key: "staged_passages", label: "Kutipan diproses", hint: "Menunggu atau sedang diperiksa" },
  { key: "scholar_reviewed_passages", label: "Diperiksa ulama", hint: "Isi hukum sudah dicek kyai/ustadz" },
  { key: "auto_checked_passages", label: "Dicek otomatis", hint: "Lolos pengecekan mesin" },
  { key: "public_passages", label: "Tampil ke publik", hint: "Bisa dibaca masyarakat" },
  { key: "restricted_passages", label: "Dibatasi", hint: "Hanya judul & halaman yang tampil" },
  { key: "quarantined_passages", label: "Karantina", hint: "Ditahan karena ada masalah" },
];

function CountTiles({ status }: { status: AdminResource<AcquisitionStatus> }) {
  if (!status.data) return null;
  const counts = status.data.counts;
  return (
    <section aria-label="Ringkasan angka" data-testid="count-tiles">
      <ul className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {TILES.map((tile) => (
          <li
            key={tile.key}
            className="rounded-2xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-4"
          >
            <p className="text-base font-semibold text-[var(--ink-secondary)]">{tile.label}</p>
            <p className="text-3xl font-bold text-[var(--ink-primary)]" data-testid={`tile-${tile.key}`}>
              {formatNumber(counts[tile.key])}
            </p>
            <p className="text-sm text-[var(--ink-secondary)]">{tile.hint}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}

/* ------------------------------- Coverage ------------------------------ */

const COVERAGE_ORDER: Record<CoverageStatus, number> = { kosong: 0, tipis: 1, cukup: 2 };
const COVERAGE_BADGE: Record<CoverageStatus, { icon: string; label: string; className: string }> = {
  kosong: { icon: "🔴", label: "Kosong", className: "bg-red-100 text-red-900" },
  tipis: { icon: "🟡", label: "Tipis", className: "bg-amber-100 text-amber-950" },
  cukup: { icon: "🟢", label: "Cukup", className: "bg-emerald-100 text-emerald-900" },
};

export function sortCoverageWorstFirst(subjects: CoverageSubject[]): CoverageSubject[] {
  return [...subjects].sort(
    (a, b) =>
      (COVERAGE_ORDER[a.status] ?? 3) - (COVERAGE_ORDER[b.status] ?? 3) ||
      a.public_passages - b.public_passages,
  );
}

function CoverageCard() {
  const coverage = useAdminResource(fetchCoverage);
  return (
    <Card
      title="Cakupan bab fiqih"
      description="Bab yang masih kosong atau tipis ada di paling atas, supaya tahu mana yang perlu ditambah."
      testId="coverage-card"
    >
      <ResourceState resource={coverage} testId="coverage">
        {(data) =>
          data.subjects.length === 0 ? (
            <p className="text-base">Belum ada data cakupan.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[32rem] text-left text-base">
                <thead>
                  <tr className="border-b border-[var(--surface-border)] text-sm text-[var(--ink-secondary)]">
                    <th scope="col" className="py-2 pr-3">Bab</th>
                    <th scope="col" className="py-2 pr-3">Keadaan</th>
                    <th scope="col" className="py-2 pr-3">Tampil / total kutipan</th>
                    <th scope="col" className="py-2 pr-3">Kitab</th>
                    <th scope="col" className="py-2">Terakhir ditambah</th>
                  </tr>
                </thead>
                <tbody>
                  {sortCoverageWorstFirst(data.subjects).map((subject) => {
                    const badge = COVERAGE_BADGE[subject.status] ?? COVERAGE_BADGE.kosong;
                    return (
                      <tr
                        key={subject.key}
                        className="border-b border-[var(--surface-border)]"
                        data-testid="coverage-row"
                      >
                        <th scope="row" className="py-2 pr-3 font-semibold">
                          {subject.label_id}
                          {subject.label_ar ? (
                            <span lang="ar" dir="rtl" className="font-arabic ms-2 text-lg font-normal">
                              {subject.label_ar}
                            </span>
                          ) : null}
                        </th>
                        <td className="py-2 pr-3">
                          <span className={`inline-flex items-center gap-1 rounded-full px-3 py-1 text-sm font-semibold ${badge.className}`}>
                            <span aria-hidden="true">{badge.icon}</span> {badge.label}
                          </span>
                        </td>
                        <td className="py-2 pr-3">
                          {formatNumber(subject.public_passages)} / {formatNumber(subject.total_passages)}
                        </td>
                        <td className="py-2 pr-3">{formatNumber(subject.books)}</td>
                        <td className="py-2">{formatDateTime(subject.last_acquired_at)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )
        }
      </ResourceState>
    </Card>
  );
}

/* ------------------------------ Quarantine ----------------------------- */

function QuarantineCard() {
  const quarantine = useAdminResource(fetchQuarantine);
  return (
    <Card
      title="Karantina"
      description="Kutipan yang ditahan sistem karena ada yang janggal. Tidak akan tampil ke publik sebelum diperiksa."
      testId="quarantine-card"
    >
      <ResourceState resource={quarantine} testId="quarantine">
        {(data) =>
          data.items.length === 0 ? (
            <p className="text-base">Tidak ada kutipan di karantina. Alhamdulillah.</p>
          ) : (
            <ul className="space-y-3">
              {data.items.map((item) => (
                <li key={item.staging_record_id} className="rounded-xl border border-[var(--surface-border)] p-4">
                  <p className="text-base font-semibold">
                    {item.book_title || "Kitab tanpa judul"}
                    {item.page_label ? ` · Hal. ${item.page_label}` : ""}
                  </p>
                  <ul className="mt-1 list-disc ps-5 text-base text-[var(--ink-secondary)]">
                    {item.reasons.map((reason) => (
                      <li key={reason}>{reason}</li>
                    ))}
                  </ul>
                  <div className="mt-2 flex flex-wrap items-center gap-3">
                    <span className="text-sm text-[var(--ink-secondary)]">{formatDateTime(item.created_at)}</span>
                    <Link
                      href={`/admin/review?record=${encodeURIComponent(item.staging_record_id)}`}
                      className={buttonClass.link}
                    >
                      Periksa kutipan ini
                    </Link>
                  </div>
                </li>
              ))}
            </ul>
          )
        }
      </ResourceState>
    </Card>
  );
}

/* ------------------------------ Failed jobs ---------------------------- */

const JOB_TYPE_LABELS: Record<string, string> = {
  discover_books: "Mencari kitab",
  discover: "Mencari kitab",
  fetch_book: "Mengambil isi kitab",
  acquire_book: "Mengambil isi kitab",
  fetch_page: "Mengambil halaman",
  stage_passages: "Memproses kutipan",
  auto_check: "Pengecekan otomatis",
  embed: "Membuat indeks makna",
  embed_passages: "Membuat indeks makna",
};

function FailedJobsCard() {
  const jobs = useAdminResource((auth, base) =>
    fetchAcquisitionJobs(auth, { status: "failed", limit: 20 }, base),
  );
  return (
    <Card title="Tugas yang gagal" description="Biasanya karena koneksi atau jatah harian habis. Sistem akan mencoba ulang." testId="failed-jobs-card">
      <ResourceState resource={jobs} testId="failed-jobs">
        {(data) =>
          data.items.length === 0 ? (
            <p className="text-base">Tidak ada tugas yang gagal.</p>
          ) : (
            <ul className="space-y-3">
              {data.items.map((job) => (
                <li key={job.id} className="rounded-xl border border-[var(--surface-border)] p-4 text-base">
                  <p className="font-semibold">
                    {JOB_TYPE_LABELS[job.job_type] ?? job.job_type} · {job.connector}
                    {job.subject_key ? ` · ${job.subject_key}` : ""}
                  </p>
                  <p className="text-[var(--ink-secondary)]">
                    Dicoba {job.attempts} kali · terakhir {formatDateTime(job.updated_at)}
                  </p>
                  {job.last_error ? (
                    <p className="mt-1 break-words text-sm text-red-800">Penyebab: {job.last_error}</p>
                  ) : null}
                </li>
              ))}
              {data.total > data.items.length ? (
                <li className="text-sm text-[var(--ink-secondary)]">
                  Dan {data.total - data.items.length} tugas gagal lainnya.
                </li>
              ) : null}
            </ul>
          )
        }
      </ResourceState>
    </Card>
  );
}

/* -------------------------------- Gemini -------------------------------- */

function modelAvailability(models: LlmModelsResponse | null, key: string, name: string): string {
  if (!models) return "Belum dicek";
  const available = models.available ?? {};
  const candidates = [available[key], available[name]];
  for (const value of candidates) {
    if (typeof value === "boolean") return value ? "✔ Tersedia" : "✖ Tidak tersedia";
    if (Array.isArray(value)) return value.includes(name) ? "✔ Tersedia" : "✖ Tidak tersedia";
    if (value && typeof value === "object" && "available" in value) {
      return (value as { available: unknown }).available ? "✔ Tersedia" : "✖ Tidak tersedia";
    }
  }
  for (const value of Object.values(available)) {
    if (Array.isArray(value) && value.includes(name)) return "✔ Tersedia";
  }
  return "Belum dicek";
}

function LlmUsageCard() {
  const usage = useAdminResource(fetchLlmUsage);
  const models = useAdminResource(fetchLlmModels);
  return (
    <Card
      title="Pemakaian Gemini (AI)"
      description="Berapa kali AI dipakai untuk merangkum jawaban dari kitab."
      testId="llm-usage-card"
    >
      <ResourceState resource={usage} testId="llm-usage">
        {(data) => (
          <div className="space-y-4">
            <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="rounded-xl border border-[var(--surface-border)] p-3">
                <dt className="text-sm text-[var(--ink-secondary)]">Permintaan hari ini</dt>
                <dd className="text-2xl font-bold">{formatNumber(data.today.requests)}</dd>
              </div>
              <div className="rounded-xl border border-[var(--surface-border)] p-3">
                <dt className="text-sm text-[var(--ink-secondary)]">Token masuk / keluar</dt>
                <dd className="text-xl font-bold">
                  {formatNumber(data.today.input_tokens)} / {formatNumber(data.today.output_tokens)}
                </dd>
              </div>
              <div className="rounded-xl border border-[var(--surface-border)] p-3">
                <dt className="text-sm text-[var(--ink-secondary)]">Dari simpanan / galat</dt>
                <dd className="text-xl font-bold">
                  {formatNumber(data.today.cache_hits)} / {formatNumber(data.today.errors)}
                </dd>
              </div>
              <div className="rounded-xl border border-[var(--surface-border)] p-3">
                <dt className="text-sm text-[var(--ink-secondary)]">Perkiraan biaya hari ini</dt>
                <dd className="text-lg font-bold" data-testid="llm-cost-today">
                  {formatCostUsd(data.today.estimated_cost_usd)}
                </dd>
              </div>
            </dl>
            <p className="text-base">
              Batas harian:{" "}
              {data.daily_request_budget === null
                ? "belum diatur"
                : `${formatNumber(data.daily_request_budget)} permintaan`}
            </p>
            <div className="space-y-1 text-base">
              <p>
                Model jawaban: <span className="font-mono">{data.models.answer_model}</span> —{" "}
                {modelAvailability(models.data, "answer_model", data.models.answer_model)}
              </p>
              <p>
                Model indeks makna: <span className="font-mono">{data.models.embedding_model}</span> —{" "}
                {modelAvailability(models.data, "embedding_model", data.models.embedding_model)}
              </p>
              {models.data?.error ? (
                <p className="text-sm text-red-800">Pengecekan model gagal: {models.data.error}</p>
              ) : null}
              {models.data?.checked_at ? (
                <p className="text-sm text-[var(--ink-secondary)]">
                  Dicek: {formatDateTime(models.data.checked_at)}
                </p>
              ) : null}
            </div>
            {data.last_7_days.length > 0 ? (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[28rem] text-left text-base">
                  <caption className="mb-2 text-left font-bold">7 hari terakhir</caption>
                  <thead>
                    <tr className="border-b border-[var(--surface-border)] text-sm text-[var(--ink-secondary)]">
                      <th scope="col" className="py-1 pr-3">Tanggal</th>
                      <th scope="col" className="py-1 pr-3">Permintaan</th>
                      <th scope="col" className="py-1 pr-3">Token</th>
                      <th scope="col" className="py-1">Biaya</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.last_7_days.map((day) => (
                      <tr key={day.date} className="border-b border-[var(--surface-border)]">
                        <td className="py-1 pr-3">{day.date}</td>
                        <td className="py-1 pr-3">{formatNumber(day.requests)}</td>
                        <td className="py-1 pr-3">{formatNumber(day.input_tokens + day.output_tokens)}</td>
                        <td className="py-1">{formatCostUsd(day.estimated_cost_usd).replace("Biaya: ", "")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : null}
          </div>
        )}
      </ResourceState>
    </Card>
  );
}

/* -------------------------------- Health -------------------------------- */

function HealthCard() {
  const health = useAdminResource((_auth, base) => fetchSystemHealth(base));
  return (
    <Card title="Kesehatan sistem" testId="health-card">
      <ResourceState resource={health}>
        {(data) => (
          <ul className="space-y-2 text-base" data-testid="health-list">
            <li>
              Server Ky.ai: {data.apiReachable ? "🟢 Berjalan" : "🔴 Tidak terhubung"}
              {data.api?.version ? ` (versi ${data.api.version})` : ""}
            </li>
            <li>
              Database: {data.databaseReachable ? "🟢 Terhubung" : "🔴 Tidak terhubung"}
              {data.database
                ? data.database.pgvector_enabled
                  ? " · pencarian makna aktif"
                  : " · pencarian makna belum aktif"
                : ""}
            </li>
          </ul>
        )}
      </ResourceState>
    </Card>
  );
}

/* --------------------------- Technical tools ---------------------------- */

function TechnicalTools() {
  const { auth, apiBaseUrl, isAdmin, handleAuthError } = useAdminSession();
  const [open, setOpen] = useState(false);
  return (
    <details
      className="rounded-2xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-5"
      onToggle={(event) => setOpen((event.target as HTMLDetailsElement).open)}
    >
      <summary className="cursor-pointer text-base font-semibold text-[var(--ink-secondary)]">
        Alat teknis (untuk tim IT)
      </summary>
      {open ? (
        <TechnicalToolsBody auth={auth} apiBaseUrl={apiBaseUrl} isAdmin={isAdmin} handleAuthError={handleAuthError} />
      ) : null}
    </details>
  );
}

function TechnicalToolsBody({
  auth,
  apiBaseUrl,
  isAdmin,
  handleAuthError,
}: {
  auth: Parameters<typeof triggerEmbeddingSync>[0];
  apiBaseUrl: string;
  isAdmin: boolean;
  handleAuthError: (error: unknown) => boolean;
}) {
  const stats = useAdminResource(fetchAdminStats);
  const metrics = useAdminResource(fetchAdminMetrics);
  const [syncing, setSyncing] = useState(false);
  const [syncResult, setSyncResult] = useState<EmbeddingSyncResponse | null>(null);
  const [syncError, setSyncError] = useState<string | null>(null);

  const sync = async () => {
    setSyncing(true);
    setSyncError(null);
    try {
      setSyncResult(await triggerEmbeddingSync(auth, { force: false, limit: 50 }, apiBaseUrl));
    } catch (err) {
      if (handleAuthError(err)) return;
      setSyncError((err as Error).message);
    } finally {
      setSyncing(false);
    }
  };

  return (
    <div className="mt-4 space-y-4 text-base">
      <ResourceState resource={stats}>
        {(s) => (
          <p>
            Sumber: {s.sources_total} · Kitab: {s.books_total} · Kutipan: {s.passages_total} (publik{" "}
            {s.passages_public_eligible}) · Indeks makna: {s.embeddings_total} · Catatan audit:{" "}
            {s.audit_events_total}
          </p>
        )}
      </ResourceState>
      <ResourceState resource={metrics}>
        {(m) => (
          <p>
            Permintaan: {m.requests_total} · Galat 4xx/5xx: {m.errors_4xx}/{m.errors_5xx} · Gagal masuk:{" "}
            {m.auth_failures} · Rata-rata {m.avg_latency_ms.toFixed(0)} ms
          </p>
        )}
      </ResourceState>
      {isAdmin ? (
        <div className="space-y-2">
          <button type="button" onClick={sync} disabled={syncing} className={buttonClass.secondary}>
            {syncing ? "Menyinkronkan..." : "Perbarui indeks makna (50 kutipan)"}
          </button>
          {syncResult ? (
            <Notice tone="success">
              Selesai: {syncResult.updated_count} diperbarui, {syncResult.skipped_count} dilewati,{" "}
              {syncResult.failed_count} gagal.
            </Notice>
          ) : null}
          {syncError ? <Notice tone="error">{syncError}</Notice> : null}
        </div>
      ) : null}
    </div>
  );
}
