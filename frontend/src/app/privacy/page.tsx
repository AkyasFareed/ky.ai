import type { Metadata } from "next";

import { appConfig } from "@/lib/config";

export const metadata: Metadata = {
  title: `Kebijakan Privasi — ${appConfig.appName}`,
  description:
    "Kebijakan privasi Ky.ai: tanpa akun untuk pengguna umum, riwayat percakapan hanya di peramban, pemrosesan pertanyaan oleh Google Gemini API, dan catatan pemeriksaan reviewer.",
};

const SECTION_CLASS = "space-y-2 text-base leading-relaxed text-[var(--ink-secondary)]";
const HEADING_CLASS = "text-lg font-semibold text-[var(--ink-primary)]";

export default function PrivacyPage() {
  return (
    <article className="mx-auto max-w-3xl space-y-6 rounded-2xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-5 sm:p-8">
      <header className="space-y-2 border-b border-[var(--surface-border)] pb-4">
        <h1 className="text-2xl font-bold tracking-tight text-[var(--ink-primary)]">
          Kebijakan Privasi
        </h1>
        <p className="text-sm text-[var(--ink-secondary)]">
          Berlaku untuk situs dan layanan {appConfig.appName} selama masa uji coba.
        </p>
      </header>

      <section className={SECTION_CLASS}>
        <h2 className={HEADING_CLASS}>1. Tanpa akun, data seminimal mungkin</h2>
        <p>
          Anda bisa bertanya, mencari di kitab, dan membuka halaman kitab tanpa membuat akun.
          Mohon jangan menulis data pribadi, data kesehatan, keuangan, atau masalah keluarga yang
          rahasia di dalam pertanyaan.
        </p>
      </section>

      <section className={SECTION_CLASS}>
        <h2 className={HEADING_CLASS}>2. Riwayat percakapan</h2>
        <p>
          Riwayat percakapan di halaman &ldquo;Tanya Ky.ai&rdquo; hanya disimpan sementara di
          peramban Anda (sessionStorage) dan hilang saat tab ditutup atau saat Anda menekan
          &ldquo;Percakapan baru&rdquo;. Saat Anda bertanya lanjutan, beberapa pesan terakhir
          dikirim bersama pertanyaan agar Ky.ai memahami konteksnya.
        </p>
      </section>

      <section className={SECTION_CLASS}>
        <h2 className={HEADING_CLASS}>3. Pemrosesan oleh Google Gemini API</h2>
        <p>
          Saat Anda bertanya atau mencari, teks pertanyaan (dan riwayat singkat percakapan) serta
          kutipan kitab yang ditemukan dikirim ke Google Gemini API untuk mencari kutipan yang
          relevan dan menyusun ringkasan. Pengiriman dilakukan melalui koneksi HTTPS yang
          terenkripsi.
        </p>
      </section>

      <section className={SECTION_CLASS}>
        <h2 className={HEADING_CLASS}>4. Catatan teknis &amp; riwayat pemeriksaan</h2>
        <p>
          Server mencatat data teknis seperlunya (jumlah permintaan, waktu proses, dan pembatasan
          akses) untuk menjaga layanan tetap stabil. Setiap tindakan reviewer (memeriksa,
          menyetujui, menolak, dan memperbaiki) disimpan dalam catatan pemeriksaan internal yang
          tidak dapat diubah, demi pertanggungjawaban.
        </p>
      </section>

      <section className={SECTION_CLASS}>
        <h2 className={HEADING_CLASS}>5. Masa uji coba</h2>
        <p>
          Selama masa uji coba, isi perpustakaan terus bertambah dan kebijakan ini dapat
          diperbarui.
        </p>
      </section>
    </article>
  );
}
