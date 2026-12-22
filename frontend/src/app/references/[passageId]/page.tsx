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
          Living References
        </p>
        <h1 className="mt-2 text-xl font-semibold text-[var(--ink-primary)]">
          Reference not available
        </h1>
        <p className="mx-auto mt-2 max-w-md text-sm text-[var(--ink-secondary)]">
          This passage either does not exist or has not yet passed Ky.ai&apos;s licensing and
          scholarly verification requirements for public display.
        </p>
      </section>
    );
  }

  return <LivingReferenceViewer reference={reference} context={context} />;
}
