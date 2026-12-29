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
    <div>
      <h1 className="sr-only">Tanya Ky.ai</h1>
      <p className="sr-only">
        Ky.ai mengutip kitab, bukan berfatwa.{" "}
        <Link href="/tentang">Bagaimana Ky.ai bekerja?</Link>
      </p>
      <AskPanel initialQuestion={initialQuestion} />
    </div>
  );
}
