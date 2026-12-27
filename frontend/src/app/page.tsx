import Link from "next/link";

import { EXAMPLE_QUESTIONS } from "@/components/chat/examples";
import { appConfig } from "@/lib/config";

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
    <div className="space-y-8">
      <section className="space-y-4">
        <h1 className="text-3xl font-bold tracking-tight text-[var(--ink-primary)] sm:text-4xl">
          {appConfig.appName} — Tanya Fiqih dari Kitab
        </h1>
        <p className="max-w-2xl text-lg leading-relaxed text-[var(--ink-secondary)]">
          Tanyakan masalah ibadah sehari-hari. Ky.ai mencarikan jawabannya di kitab-kitab
          madzhab Syafi&apos;i dan menunjukkan kutipannya, supaya Anda bisa memeriksanya sendiri.
        </p>

        <form action="/ask" method="get" role="search" aria-label="Mulai bertanya" className="space-y-2">
          <label htmlFor="home-question" className="block text-base font-semibold text-[var(--ink-primary)]">
            Tulis pertanyaan Anda
          </label>
          <div className="flex flex-col gap-2 sm:flex-row">
            <input
              id="home-question"
              name="q"
              type="text"
              required
              maxLength={1500}
              placeholder="Misalnya: Apa saja yang membatalkan wudhu?"
              className="min-h-12 w-full flex-1 rounded-xl border border-[var(--surface-border)] bg-white px-4 py-3 text-base text-[var(--ink-primary)] focus:border-[var(--accent-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-primary)]/20"
            />
            <button
              type="submit"
              className="min-h-12 rounded-xl bg-[var(--accent-primary)] px-6 py-3 text-base font-semibold text-white hover:opacity-90"
            >
              Tanya Ky.ai
            </button>
          </div>
        </form>

        <div>
          <p className="text-sm font-semibold text-[var(--ink-primary)]">Contoh pertanyaan:</p>
          <ul className="mt-2 flex flex-wrap gap-2">
            {EXAMPLE_QUESTIONS.filter((q) => !/[؀-ۿ]/.test(q)).map((example) => (
              <li key={example}>
                <Link
                  href={`/ask?q=${encodeURIComponent(example)}`}
                  className="inline-flex min-h-10 items-center rounded-full border border-[var(--accent-primary)]/40 bg-white px-3.5 py-2 text-sm font-medium text-[var(--accent-primary)] hover:bg-[var(--accent-subtle)]"
                >
                  {example}
                </Link>
              </li>
            ))}
          </ul>
        </div>

        <div className="flex flex-wrap gap-3 pt-1">
          <Link
            href="/ask"
            className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-[var(--accent-primary)] px-5 py-2.5 text-base font-semibold text-white hover:opacity-90"
          >
            Mulai percakapan
            <span aria-hidden="true">&rarr;</span>
          </Link>
          <Link
            href="/search"
            className="inline-flex min-h-11 items-center rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] px-5 py-2.5 text-base font-semibold text-[var(--ink-primary)] hover:bg-[var(--surface-subtle)]"
          >
            Cari langsung di kitab
          </Link>
        </div>
      </section>

      <section aria-labelledby="prinsip-heading" className="space-y-3">
        <h2 id="prinsip-heading" className="text-xl font-semibold text-[var(--ink-primary)]">
          Yang perlu Anda ketahui
        </h2>
        <div className="grid gap-4 sm:grid-cols-2">
          {PRINCIPLES.map((item) => (
            <article
              key={item.title}
              className="rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-5"
            >
              <h3 className="text-base font-semibold text-[var(--ink-primary)]">{item.title}</h3>
              <p className="mt-1 text-base leading-relaxed text-[var(--ink-secondary)]">{item.text}</p>
            </article>
          ))}
        </div>
        <p className="text-base">
          <Link href="/tentang" className="font-medium text-[var(--accent-primary)] underline underline-offset-2">
            Baca selengkapnya: Bagaimana Ky.ai bekerja
          </Link>
        </p>
      </section>
    </div>
  );
}
