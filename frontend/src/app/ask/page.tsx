import type { Metadata } from "next";
import Link from "next/link";

import { AskPanel } from "@/components/chat/AskPanel";
import { appConfig } from "@/lib/config";

export const metadata: Metadata = {
  title: `Tanya Ky.ai — ${appConfig.appName}`,
  description:
    "Tanyakan masalah fiqih dalam bahasa Indonesia atau Arab. Ky.ai menjawab dengan kutipan kitab yang bisa dicek, dan berterus terang jika rujukannya belum ada.",
};

interface AskPageProps {
  searchParams?: Promise<{ q?: string | string[] }>;
}

export default async function AskPage({ searchParams }: AskPageProps) {
  const params = (await searchParams) ?? {};
  const rawQ = Array.isArray(params.q) ? params.q[0] : params.q;
  const initialQuestion = rawQ ? rawQ.slice(0, 1500) : undefined;

  return (
    <div className="space-y-4">
      <section className="space-y-1">
        <h1 className="text-2xl font-bold tracking-tight text-[var(--ink-primary)] sm:text-3xl">
          Tanya Ky.ai
        </h1>
        <p className="text-base leading-relaxed text-[var(--ink-secondary)]">
          Ky.ai mengutip kitab, bukan berfatwa.{" "}
          <Link href="/tentang" className="font-medium text-[var(--accent-primary)] underline underline-offset-2">
            Bagaimana Ky.ai bekerja?
          </Link>
        </p>
      </section>

      <AskPanel initialQuestion={initialQuestion} />
    </div>
  );
}
