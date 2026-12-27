"use client";

import { useState } from "react";

import {
  decideBookLicense,
  fetchAcquisitionBooks,
  type AcquisitionBook,
  type BookLicenseDecision,
} from "@/lib/adminOps";
import { FEATURE_UNAVAILABLE_MESSAGE, isFeatureUnavailable } from "@/lib/adminReview";

import { useAdminSession } from "./AdminSession";
import { ResourceState } from "./ResourceState";
import { Card, Notice, buttonClass, formatNumber, inputClass, labelClass } from "./ui";
import { useAdminResource } from "./useAdminResource";

export const MIN_EVIDENCE_LENGTH = 10;

export const LICENSE_DECISIONS: ReadonlyArray<{
  id: BookLicenseDecision;
  label: string;
  tone: "primary" | "warning" | "danger";
  meaning: string;
}> = [
  {
    id: "approved",
    label: "Setujui",
    tone: "primary",
    meaning:
      "Teks lengkap kitab ini boleh ditampilkan ke publik. Secara hukum, Anda menyatakan kitab ini bebas hak cipta (misalnya pengarangnya sudah lama wafat dan edisinya tidak dilindungi) atau Ky.ai sudah mendapat izin dari penerbit.",
  },
  {
    id: "restricted",
    label: "Batasi",
    tone: "warning",
    meaning:
      "Hanya judul, pengarang dan nomor halaman yang tampil ke publik. Teks lengkapnya tidak ditampilkan.",
  },
  {
    id: "rejected",
    label: "Tolak",
    tone: "danger",
    meaning: "Kitab ini tidak dipakai sama sekali dan tidak akan tampil ke publik.",
  },
];

export function LicenseBooksCard({ onDecided }: { onDecided?: () => void }) {
  const books = useAdminResource((auth, base) => fetchAcquisitionBooks(auth, "pending", base));
  return (
    <Card
      title="Kitab menunggu keputusan lisensi"
      description="Sebelum teks lengkap sebuah kitab boleh tampil ke publik, admin harus memutuskan status hak ciptanya."
      testId="license-books-card"
    >
      <ResourceState resource={books} testId="license-books">
        {(data) =>
          data.items.length === 0 ? (
            <p className="text-base">Tidak ada kitab yang menunggu keputusan.</p>
          ) : (
            <ul className="space-y-4">
              {data.items.map((book) => (
                <LicenseBookItem
                  key={book.id}
                  book={book}
                  onDone={() => {
                    books.setData({
                      items: data.items.filter((item) => item.id !== book.id),
                      total: Math.max(0, data.total - 1),
                    });
                    onDecided?.();
                  }}
                />
              ))}
            </ul>
          )
        }
      </ResourceState>
    </Card>
  );
}

function LicenseBookItem({ book, onDone }: { book: AcquisitionBook; onDone: () => void }) {
  const { auth, apiBaseUrl, isAdmin, handleAuthError } = useAdminSession();
  const [decision, setDecision] = useState<BookLicenseDecision | null>(null);
  const [evidence, setEvidence] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const evidenceId = `license-evidence-${book.id}`;
  const chosen = LICENSE_DECISIONS.find((d) => d.id === decision);
  const evidenceOk = evidence.trim().length >= MIN_EVIDENCE_LENGTH;

  const submit = async () => {
    if (!decision || !evidenceOk) return;
    setBusy(true);
    setError(null);
    try {
      await decideBookLicense(auth, book.id, decision, evidence.trim(), apiBaseUrl);
      onDone();
    } catch (err) {
      if (handleAuthError(err)) return;
      setError(isFeatureUnavailable(err) ? FEATURE_UNAVAILABLE_MESSAGE : (err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <li className="space-y-3 rounded-xl border border-[var(--surface-border)] p-4" data-testid="license-book">
      <div>
        <p className="text-lg font-semibold">{book.title}</p>
        <p className="text-base text-[var(--ink-secondary)]">
          {book.author_name || "Pengarang belum diketahui"}
          {book.author_death_year_hijri ? ` · wafat ${book.author_death_year_hijri} H` : ""} ·{" "}
          {book.connector} · {formatNumber(book.passages_staged)} kutipan diproses
        </p>
      </div>
      {isAdmin ? (
        <div className="flex flex-wrap gap-2" role="group" aria-label={`Keputusan lisensi ${book.title}`}>
          {LICENSE_DECISIONS.map((option) => (
            <button
              key={option.id}
              type="button"
              aria-pressed={decision === option.id}
              onClick={() => setDecision(option.id)}
              className={decision === option.id ? buttonClass[option.tone] : buttonClass.secondary}
            >
              {option.label}
            </button>
          ))}
        </div>
      ) : (
        <p className="text-base text-[var(--ink-secondary)]">Keputusan lisensi hanya oleh admin.</p>
      )}
      {chosen ? (
        <div className="space-y-3 rounded-xl bg-[var(--surface-subtle)] p-4">
          <p className="text-base">
            <strong>Artinya:</strong> {chosen.meaning}
          </p>
          <label htmlFor={evidenceId} className={labelClass}>
            Bukti atau alasan (wajib, minimal {MIN_EVIDENCE_LENGTH} huruf)
          </label>
          <textarea
            id={evidenceId}
            rows={3}
            value={evidence}
            onChange={(event) => setEvidence(event.target.value)}
            placeholder="Contoh: Pengarang wafat 974 H; edisi cetak lama tanpa tahqiq baru."
            className={inputClass}
          />
          <button
            type="button"
            onClick={submit}
            disabled={!evidenceOk || busy}
            className={buttonClass[chosen.tone]}
          >
            {busy ? "Menyimpan..." : `Simpan keputusan: ${chosen.label}`}
          </button>
        </div>
      ) : null}
      {error ? <Notice tone="error">{error}</Notice> : null}
    </li>
  );
}
