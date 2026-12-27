import type { Metadata } from "next";

import { appConfig } from "@/lib/config";

export const metadata: Metadata = {
  title: `Ketentuan & Penafian — ${appConfig.appName}`,
  description:
    "Ketentuan penggunaan dan penafian Ky.ai: bukan mufti, madzhab Syafi'i sebagai bawaan, jujur jika rujukan belum ada, dan saran bertanya kepada kyai untuk masalah berat.",
};

const SECTION_CLASS = "space-y-2 text-base leading-relaxed text-[var(--ink-secondary)]";
const HEADING_CLASS = "text-lg font-semibold text-[var(--ink-primary)]";

export default function TermsPage() {
  return (
    <article className="mx-auto max-w-3xl space-y-6 rounded-2xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-5 sm:p-8">
      <header className="space-y-2 border-b border-[var(--surface-border)] pb-4">
        <h1 className="text-2xl font-bold tracking-tight text-[var(--ink-primary)]">
          Ketentuan Penggunaan &amp; Penafian
        </h1>
        <p className="text-sm text-[var(--ink-secondary)]">
          Mohon dibaca sebelum menggunakan informasi dari {appConfig.appName}.
        </p>
      </header>

      <section className={SECTION_CLASS}>
        <h2 className={HEADING_CLASS}>1. Bukan mufti dan bukan pengganti kyai</h2>
        <p>
          {appConfig.appName} adalah alat bantu untuk mencari rujukan kitab. {appConfig.appName}{" "}
          <strong>bukan mufti</strong>, tidak mengeluarkan fatwa, dan{" "}
          <strong>bukan pengganti bertanya kepada kyai, ustadz, atau ulama</strong>.{" "}
          {appConfig.appName} merujuk tradisi keilmuan NU, tetapi bukan layanan resmi NU atau
          lembaga keagamaan mana pun.
        </p>
      </section>

      <section className={SECTION_CLASS}>
        <h2 className={HEADING_CLASS}>2. Madzhab Syafi&apos;i sebagai bawaan</h2>
        <p>
          Secara bawaan, jawaban mengutamakan madzhab Syafi&apos;i. Anda bisa memilih
          &ldquo;Bandingkan 4 madzhab&rdquo; untuk melihat pendapat Hanafi, Maliki, dan Hanbali;
          setiap pendapat selalu ditandai madzhabnya dan tidak dicampur.
        </p>
      </section>

      <section className={SECTION_CLASS}>
        <h2 className={HEADING_CLASS}>3. Jujur jika rujukan belum ada &amp; masalah berat</h2>
        <p>
          Ketepatan lebih penting daripada selalu menjawab. Jika rujukan yang cukup belum
          ditemukan, {appConfig.appName} akan mengatakannya terus terang dan tidak menebak. Untuk
          masalah berat seperti talak/khulu&apos;, waris, hak asuh anak, pidana, atau keadaan darurat
          medis dan jiwa, {appConfig.appName} selalu menyarankan Anda bertanya langsung kepada
          kyai/ustadz dan pihak yang berwenang.
        </p>
      </section>

      <section className={SECTION_CLASS}>
        <h2 className={HEADING_CLASS}>4. Penjelasan umum dari AI</h2>
        <p>
          Sebagian jawaban berupa &ldquo;penjelasan umum dari AI&rdquo; yang diberi tanda biru.
          Penjelasan ini bukan kutipan kitab dan bukan fatwa, sehingga tidak boleh dijadikan dasar
          hukum.
        </p>
      </section>

      <section className={SECTION_CLASS}>
        <h2 className={HEADING_CLASS}>5. Keterbatasan masa uji coba</h2>
        <p>
          Selama masa uji coba, isi perpustakaan masih terus bertambah. Sebagian kutipan belum
          memiliki gambar scan halaman atau terjemah yang sudah diperiksa. Selalu periksa teks Arab
          asli dan keterangan kitabnya di &ldquo;halaman kitab&rdquo; sebelum mengutip atau
          mengamalkan.
        </p>
      </section>
    </article>
  );
}
