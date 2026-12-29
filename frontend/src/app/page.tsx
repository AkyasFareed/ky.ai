import Link from "next/link";
import type { ComponentType } from "react";

import { EXAMPLE_QUESTIONS } from "@/components/chat/examples";
import {
  IconArrowRight,
  IconBook,
  IconChat,
  IconCoins,
  IconDrop,
  IconGrid,
  IconHeart,
  IconKaaba,
  IconMoon,
  IconMosque,
  IconSearch,
  IconShield,
} from "@/components/layout/icons";

type Tile = {
  label: string;
  href: string;
  Icon: ComponentType<{ size?: number }>;
  tone: string;
};

const askHref = (q: string) => `/ask?q=${encodeURIComponent(q)}`;

/** Topic shortcuts, shown like a tool launcher. Each opens the chat with a starter question. */
const TOPIC_TILES: ReadonlyArray<Tile> = [
  { label: "Thaharah", href: askHref("Apa itu thaharah dan pembagiannya?"), Icon: IconDrop, tone: "text-sky-800 bg-sky-50 border-sky-200" },
  { label: "Shalat", href: askHref("Apa saja rukun shalat?"), Icon: IconMosque, tone: "text-emerald-800 bg-emerald-50 border-emerald-200" },
  { label: "Puasa", href: askHref("Apa saja yang membatalkan puasa?"), Icon: IconMoon, tone: "text-amber-800 bg-amber-50 border-amber-200" },
  { label: "Zakat", href: askHref("Siapa saja yang wajib membayar zakat fitrah?"), Icon: IconCoins, tone: "text-amber-800 bg-amber-50 border-amber-200" },
  { label: "Haji", href: askHref("Apa saja rukun haji?"), Icon: IconKaaba, tone: "text-stone-800 bg-stone-100 border-stone-300" },
  { label: "Nikah", href: askHref("Apa saja rukun nikah?"), Icon: IconHeart, tone: "text-red-800 bg-red-50 border-red-200" },
  { label: "Cari Kitab", href: "/search", Icon: IconBook, tone: "text-emerald-800 bg-emerald-50 border-emerald-200" },
  { label: "Semua", href: "/ask", Icon: IconGrid, tone: "text-[var(--ink-primary)] bg-[var(--surface-subtle)] border-[var(--surface-border)]" },
];

const PRINCIPLES = [
  {
    title: "Pustakawan, bukan mufti",
    text: "Ky.ai menunjukkan apa yang tertulis di kitab beserta halamannya. Ky.ai tidak berijtihad dan tidak memberi fatwa.",
  },
  {
    title: "Bisa dicek sendiri",
    text: "Setiap kutipan menampilkan teks Arab asli, terjemah, dan tautan ke halaman kitabnya.",
  },
  {
    title: "Jujur jika belum tahu",
    text: "Jika rujukannya belum ada, Ky.ai mengatakannya terus terang dan tidak menebak.",
  },
  {
    title: "Madzhab Syafi'i",
    text: "Rujukan utama madzhab Syafi'i, merujuk tradisi keilmuan NU. Anda bisa membandingkan 4 madzhab.",
  },
] as const;

export default function HomePage() {
  return (
    <div className="space-y-10">
      {/* Greeting + big question box */}
      <section className="space-y-6 pt-2 text-center sm:pt-6">
        <div className="space-y-2">
          <p lang="ar" dir="rtl" className="font-arabic text-2xl text-[var(--gold)]">
            السَّلَامُ عَلَيْكُمْ
          </p>
          <h1 className="text-3xl font-bold tracking-tight text-[var(--ink-primary)] sm:text-4xl">
            Mau tanya apa hari ini?
          </h1>
          <p className="mx-auto max-w-2xl text-base leading-relaxed text-[var(--ink-secondary)]">
            Ky.ai — Tanya Fiqih dari Kitab. Jawaban dicarikan di kitab-kitab madzhab Syafi&apos;i,
            lengkap dengan kutipan yang bisa Anda periksa sendiri.
          </p>
        </div>

        <form
          action="/ask"
          method="get"
          role="search"
          aria-label="Mulai bertanya"
          className="mx-auto max-w-3xl"
        >
          <label htmlFor="home-question" className="sr-only">
            Tulis pertanyaan Anda
          </label>
          <div className="flex items-center gap-2 rounded-2xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-2 pl-4 shadow-[0_0_0_1px_rgba(52,192,122,0.04),0_20px_60px_-30px_rgba(52,192,122,0.35)] focus-within:border-[var(--accent-primary)]">
            <span className="text-[var(--ink-muted)]">
              <IconSearch />
            </span>
            <input
              id="home-question"
              name="q"
              type="text"
              required
              maxLength={1500}
              placeholder="Misalnya: Apa saja yang membatalkan wudhu?"
              className="min-h-12 w-full flex-1 bg-transparent px-1 text-base focus:outline-none"
            />
            <button
              type="submit"
              className="min-h-11 shrink-0 cursor-pointer rounded-xl bg-[var(--gold)] px-5 text-base font-semibold text-[var(--on-gold)] transition-opacity hover:opacity-90"
            >
              Tanya
            </button>
          </div>
        </form>
      </section>

      {/* Topic launcher */}
      <section aria-labelledby="topik-heading">
        <h2 id="topik-heading" className="sr-only">
          Pilih topik
        </h2>
        <ul className="grid grid-cols-4 gap-3 sm:grid-cols-8">
          {TOPIC_TILES.map(({ label, href, Icon, tone }) => (
            <li key={label}>
              <Link
                href={href}
                className="group flex flex-col items-center gap-2 rounded-xl p-2 text-center transition-colors hover:bg-[var(--surface-card)]"
              >
                <span
                  className={`flex h-12 w-12 items-center justify-center rounded-xl border transition-transform group-hover:-translate-y-0.5 sm:h-14 sm:w-14 ${tone}`}
                >
                  <Icon size={24} />
                </span>
                <span className="text-sm font-medium text-[var(--ink-primary)]">{label}</span>
              </Link>
            </li>
          ))}
        </ul>
      </section>

      {/* Source strip */}
      <section className="flex flex-col gap-3 rounded-2xl border border-[var(--surface-border)] bg-[var(--surface-card)]/70 px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
        <p className="text-sm font-medium text-[var(--ink-primary)]">Rujukan Ky.ai berasal dari</p>
        <ul className="flex flex-wrap items-center gap-x-5 gap-y-2 text-sm text-[var(--ink-secondary)]">
          <li className="flex items-center gap-2">
            <IconBook size={16} /> Maktabah Syamilah
          </li>
          <li className="flex items-center gap-2">
            <IconShield size={16} /> Reviewer kyai/ustadz
          </li>
          <li>
            <Link href="/tentang" className="inline-flex items-center gap-1 font-semibold text-[var(--accent-primary)] hover:underline">
              Cara kerja <IconArrowRight size={14} />
            </Link>
          </li>
        </ul>
      </section>

      {/* Two panels: examples + start chat */}
      <section className="grid gap-4 md:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <div className="rounded-2xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-5">
          <p className="text-sm font-semibold text-[var(--ink-primary)]">Contoh pertanyaan:</p>
          <ul className="mt-3 space-y-1">
            {EXAMPLE_QUESTIONS.filter((q) => !/[؀-ۿ]/.test(q)).map((example) => (
              <li key={example}>
                <Link
                  href={askHref(example)}
                  className="flex min-h-10 items-center gap-3 rounded-lg px-2 py-2 text-sm text-[var(--ink-secondary)] transition-colors hover:bg-[var(--surface-subtle)] hover:text-[var(--ink-primary)]"
                >
                  <span className="h-2.5 w-2.5 shrink-0 rounded-sm bg-[var(--gold)]" aria-hidden="true" />
                  {example}
                </Link>
              </li>
            ))}
          </ul>
        </div>

        <div className="flex flex-col items-center justify-center gap-3 rounded-2xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-6 text-center">
          <svg width="150" height="86" viewBox="0 0 150 86" aria-hidden="true" focusable="false">
            <g fill="none" stroke="var(--surface-raised)" strokeWidth="1.5">
              <rect x="34" y="4" width="34" height="26" rx="3" />
              <rect x="4" y="42" width="50" height="34" rx="3" />
              <rect x="86" y="30" width="60" height="44" rx="3" />
              <path d="M68 17c14 0 8 32 18 32M54 59c14 0 20-10 32-10" stroke="var(--accent-primary)" strokeOpacity="0.5" />
            </g>
            <path d="M104 44h24M104 52h18M104 60h22" stroke="var(--gold)" strokeOpacity="0.6" strokeWidth="2" strokeLinecap="round" />
          </svg>
          <p className="text-base font-semibold text-[var(--ink-primary)]">Mulai percakapan</p>
          <p className="max-w-sm text-sm text-[var(--ink-secondary)]">
            Bertanya beruntun seperti mengobrol. Setiap jawaban diberi label asal rujukannya.
          </p>
          <div className="flex flex-wrap justify-center gap-2 pt-1">
            <Link
              href="/ask"
              className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-[var(--accent-primary)] px-5 py-2 text-sm font-semibold text-[var(--on-accent)] hover:opacity-90"
            >
              <IconChat size={16} /> Mulai percakapan
            </Link>
            <Link
              href="/search"
              className="inline-flex min-h-11 items-center rounded-xl border border-[var(--surface-border)] px-5 py-2 text-sm font-semibold text-[var(--ink-primary)] hover:bg-[var(--surface-subtle)]"
            >
              Cari langsung di kitab
            </Link>
          </div>
        </div>
      </section>

      {/* Principles */}
      <section aria-labelledby="prinsip-heading" className="space-y-3">
        <h2 id="prinsip-heading" className="text-lg font-semibold text-[var(--ink-primary)]">
          Yang perlu Anda ketahui
        </h2>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {PRINCIPLES.map((item) => (
            <article
              key={item.title}
              className="rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-4"
            >
              <h3 className="text-sm font-semibold text-[var(--gold)]">{item.title}</h3>
              <p className="mt-1 text-sm leading-relaxed text-[var(--ink-secondary)]">{item.text}</p>
            </article>
          ))}
        </div>
      </section>
    </div>
  );
}
