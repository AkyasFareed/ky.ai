import { LivingReferenceViewer } from "@/components/references/LivingReferenceViewer";
import { fetchLivingReferenceBundle } from "@/lib/references";

interface ReferencePageProps {
  params: Promise<{ passageId: string }>;
}

export default async function ReferenceDetailPage({ params }: ReferencePageProps) {
  const { passageId } = await params;
  const { reference, context } = await fetchLivingReferenceBundle(passageId);

  if (!reference || !context) {
    return (
      <section className="rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-8 text-center">
        <p className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-primary)]">
          Halaman Kitab
        </p>
        <h1 className="mt-2 text-xl font-semibold text-[var(--ink-primary)]">
          Kutipan belum bisa ditampilkan
        </h1>
        <p className="mx-auto mt-2 max-w-md text-sm text-[var(--ink-secondary)]">
          Kutipan ini tidak ditemukan, atau belum lolos pemeriksaan dan izin tampil publik di
          Ky.ai.
        </p>
      </section>
    );
  }

  return <LivingReferenceViewer reference={reference} context={context} />;
}
