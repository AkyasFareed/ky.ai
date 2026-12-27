import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";

import { appConfig } from "@/lib/config";

export const metadata: Metadata = {
  title: `Bagaimana Ky.ai bekerja — ${appConfig.appName}`,
  description:
    "Penjelasan sederhana cara kerja Ky.ai: pustakawan bukan mufti, sumber bertingkat, diperiksa manusia, dua mode jawaban, tanpa manipulasi, dan keterbatasannya.",
};

const BADGES = [
  { emoji: "🟢", label: "Dari kitab, sudah diperiksa ulama", text: "Kutipan kitab yang sudah diperiksa oleh reviewer/ulama." },
  { emoji: "🟡", label: "Dari kitab, dicek otomatis", text: "Kutipan kitab yang dicek otomatis oleh sistem, tetapi belum diperiksa ulama." },
  { emoji: "🔵", label: "Penjelasan umum dari AI", text: "Penjelasan umum untuk memahami istilah atau konsep. Bukan kutipan kitab, bukan fatwa." },
  { emoji: "⚪", label: "Belum ada rujukan", text: "Ky.ai belum menemukan rujukan yang cukup, sehingga tidak menjawab." },
] as const;

function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section aria-labelledby={id} className="space-y-2 text-base leading-relaxed text-[var(--ink-secondary)]">
      <h2 id={id} className="text-xl font-semibold text-[var(--ink-primary)]">
        {title}
      </h2>
      {children}
    </section>
  );
}

export default function TentangPage() {
  return (
    <article className="mx-auto max-w-3xl space-y-8 rounded-2xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-5 sm:p-8">
      <header className="space-y-2 border-b border-[var(--surface-border)] pb-4">
        <h1 className="text-2xl font-bold tracking-tight text-[var(--ink-primary)] sm:text-3xl">
          Bagaimana Ky.ai bekerja
        </h1>
        <p className="text-base text-[var(--ink-secondary)]">
          Penjelasan singkat dengan bahasa sederhana, agar Anda tahu kapan jawaban Ky.ai bisa
          dijadikan pegangan dan kapan harus bertanya langsung kepada kyai.
        </p>
      </header>

      <Section id="pustakawan" title="1. Pustakawan, bukan mufti">
        <p>
          Ky.ai bekerja seperti santri yang membantu mencarikan ibarat di kitab. Ky.ai menjawab:
          &ldquo;Dalam kitab ini, juz sekian, halaman sekian, disebutkan begini.&rdquo; Ky.ai{" "}
          <strong>tidak berijtihad</strong> dan <strong>tidak mengeluarkan fatwa</strong>. Untuk
          kasus pribadi Anda, silakan sowan atau bertanya kepada kyai/ustadz setempat.
        </p>
      </Section>

      <Section id="sumber" title="2. Sumber bertingkat">
        <p>
          Ky.ai mengutamakan madzhab Syafi&apos;i dan merujuk tradisi keilmuan NU. Sumber disusun
          bertingkat, misalnya:
        </p>
        <ul className="list-disc space-y-1 pl-6">
          <li>Keputusan Bahtsul Masail</li>
          <li>Kitab mu&apos;tamad madzhab Syafi&apos;i</li>
          <li>Kitab rujukan yang lazim dikaji di pesantren</li>
          <li>Tanya-jawab komunitas — selalu diberi label &ldquo;bukan fatwa resmi&rdquo;</li>
        </ul>
        <p>
          Urutan dan daftar kitab ditetapkan oleh manusia (dewan reviewer), bukan oleh AI atau
          programmer. Al-Qur&apos;an dan hadits ditampilkan sebagai dalil yang dikutip oleh kitab,
          bukan ditafsirkan sendiri oleh AI.
        </p>
      </Section>

      <Section id="diperiksa" title="3. Diperiksa manusia">
        <p>
          Sebelum tampil, kutipan diperiksa: apakah teks Arabnya sama persis dengan kitab, apakah
          judul dan halamannya benar, dan apakah terjemahnya tepat. Setiap kutipan diberi tanda
          apakah sudah diperiksa ulama atau baru dicek otomatis.
        </p>
      </Section>

      <Section id="mode" title="4. Dua mode jawaban">
        <p>
          <strong>Jawaban dari kitab</strong> — ringkasan yang disusun AI dari kutipan kitab. Setiap
          kalimat harus bersandar pada kutipan yang ditampilkan di bawahnya.
        </p>
        <p>
          <strong>Penjelasan umum</strong> — untuk pertanyaan seperti &ldquo;apa itu
          wudhu?&rdquo;, Ky.ai bisa memberi penjelasan umum. Penjelasan ini diberi warna biru dan
          tanda khusus karena <strong>bukan kutipan kitab dan bukan fatwa</strong>.
        </p>
        <p>Arti tanda warna pada setiap jawaban:</p>
        <ul className="space-y-2">
          {BADGES.map((badge) => (
            <li key={badge.label} className="rounded-lg bg-[var(--surface-bg)] px-3 py-2">
              <span aria-hidden="true">{badge.emoji} </span>
              <strong className="text-[var(--ink-primary)]">{badge.label}.</strong> {badge.text}
            </li>
          ))}
        </ul>
      </Section>

      <Section id="manipulasi" title="5. Tidak ada manipulasi">
        <ul className="list-disc space-y-1 pl-6">
          <li>Teks Arab asli tidak diubah.</li>
          <li>Kutipan diambil dari perpustakaan Ky.ai, bukan dikarang oleh AI.</li>
          <li>Jika ada perbedaan pendapat dalam rujukan, semua pendapat ditampilkan.</li>
          <li>Tidak ada sponsor atau titipan yang mengatur urutan sumber.</li>
          <li>
            Setiap jawaban punya keterangan (tombol &ldquo;ℹ️ Detail&rdquo;): model AI dan versi
            instruksi yang dipakai.
          </li>
        </ul>
      </Section>

      <Section id="keterbatasan" title="6. Keterbatasan">
        <ul className="list-disc space-y-1 pl-6">
          <li>Ky.ai tidak akan pernah setara dengan kyai. Ky.ai hanya membantu menemukan ibarat lebih cepat.</li>
          <li>Isi perpustakaan masih terus ditambah, sehingga banyak pertanyaan belum bisa dijawab.</li>
          <li>Teks digital kitab bisa memuat salah ketik dari sumbernya; karena itu pemeriksaan manusia tetap wajib.</li>
          <li>AI adalah layanan pihak ketiga yang perilakunya bisa berubah; versi model dicatat di setiap jawaban.</li>
          <li>Fokus saat ini madzhab Syafi&apos;i.</li>
          <li>
            Masalah berat seperti talak, waris, atau hak asuh selalu disarankan untuk ditanyakan
            langsung kepada kyai/ustadz.
          </li>
        </ul>
        <p className="text-sm">
          Ky.ai merujuk tradisi keilmuan NU, tetapi bukan layanan resmi NU.
        </p>
      </Section>

      <p className="flex flex-wrap gap-4 border-t border-[var(--surface-border)] pt-4 text-base">
        <Link href="/ask" className="font-semibold text-[var(--accent-primary)] underline underline-offset-2">
          Mulai bertanya
        </Link>
        <Link href="/privacy" className="text-[var(--accent-primary)] underline underline-offset-2">
          Kebijakan Privasi
        </Link>
        <Link href="/terms" className="text-[var(--accent-primary)] underline underline-offset-2">
          Ketentuan &amp; Penafian
        </Link>
      </p>
    </article>
  );
}
