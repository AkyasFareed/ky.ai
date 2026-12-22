"use client";

import { useState } from "react";

import { BibliographicPanel } from "@/components/references/BibliographicPanel";
import { DigitalTextPanel } from "@/components/references/DigitalTextPanel";
import { ScanViewerPanel } from "@/components/references/ScanViewerPanel";
import type {
  LivingReferenceData,
  PublicAnchor,
  ReferenceContextData,
} from "@/lib/references";

interface LivingReferenceViewerProps {
  reference: LivingReferenceData;
  context: ReferenceContextData;
}

type MobileTab = "scan" | "text" | "details";

export function LivingReferenceViewer({
  reference,
  context,
}: LivingReferenceViewerProps) {
  const [activePageIndex, setActivePageIndex] = useState<number>(0);
  const [activePassageId, setActivePassageId] = useState<string>(reference.passage_id);
  const [activeAnchorId, setActiveAnchorId] = useState<string | null>(
    reference.pages[0]?.anchors[0]?.id ?? null,
  );
  const [mobileTab, setMobileTab] = useState<MobileTab>("scan");

  const handleSelectPassage = (passageId: string) => {
    setActivePassageId(passageId);
    const matchingPageIdx = reference.pages.findIndex((page) =>
      page.anchors.some((anchor) => anchor.passage_id === passageId),
    );
    if (matchingPageIdx >= 0) {
      setActivePageIndex(matchingPageIdx);
      const firstAnchor = reference.pages[matchingPageIdx].anchors.find(
        (anchor) => anchor.passage_id === passageId,
      );
      setActiveAnchorId(firstAnchor?.id ?? null);
    } else {
      setActiveAnchorId(null);
    }
  };

  const handleSelectAnchor = (anchor: PublicAnchor) => {
    setActiveAnchorId(anchor.id);
    setActivePassageId(anchor.passage_id);
  };

  const handleSelectPageIndex = (nextIndex: number) => {
    setActivePageIndex(nextIndex);
    const nextAnchor = reference.pages[nextIndex]?.anchors[0] ?? null;
    setActiveAnchorId(nextAnchor?.id ?? null);
  };

  const scanPanel = (
    <ScanViewerPanel
      pages={reference.pages}
      activePageIndex={activePageIndex}
      activePassageId={activePassageId}
      activeAnchorId={activeAnchorId}
      onSelectPageIndex={handleSelectPageIndex}
      onSelectAnchor={handleSelectAnchor}
    />
  );

  const textPanel = (
    <DigitalTextPanel
      currentPassage={context.current_passage}
      previousPassages={context.previous_passages}
      nextPassages={context.next_passages}
      activePassageId={activePassageId}
      onSelectPassage={handleSelectPassage}
    />
  );

  const detailsPanel = (
    <BibliographicPanel
      bibliographic={reference.bibliographic}
      verification={reference.verification}
    />
  );

  return (
    <div className="space-y-6">
      <header className="space-y-1">
        <p className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-primary)]">
          Living References
        </p>
        <h1 className="text-2xl font-bold tracking-tight text-[var(--ink-primary)]">
          {reference.bibliographic.title_latin ?? reference.bibliographic.source_name}
        </h1>
        {reference.bibliographic.title_arabic && (
          <p dir="rtl" lang="ar" className="font-arabic text-right text-xl text-[var(--ink-secondary)]">
            {reference.bibliographic.title_arabic}
          </p>
        )}
      </header>

      {/* Mobile Segmented Tabs */}
      <div className="lg:hidden">
        <div
          role="tablist"
          aria-label="Living Reference view sections"
          className="grid grid-cols-3 rounded-lg border border-[var(--surface-border)] bg-[var(--surface-subtle)] p-1"
        >
          {(
            [
              { id: "scan", label: "Scan" },
              { id: "text", label: "Digital Text" },
              { id: "details", label: "Details" },
            ] as const
          ).map((tab) => (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={mobileTab === tab.id}
              onClick={() => setMobileTab(tab.id)}
              className={`rounded-md px-3 py-2 text-xs font-semibold transition-colors ${
                mobileTab === tab.id
                  ? "bg-white text-[var(--accent-primary)] shadow-xs"
                  : "text-[var(--ink-secondary)]"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <div className="mt-4">
          {mobileTab === "scan" && scanPanel}
          {mobileTab === "text" && textPanel}
          {mobileTab === "details" && detailsPanel}
        </div>
      </div>

      {/* Desktop Two-Panel Coordinated Layout */}
      <div className="hidden lg:grid lg:grid-cols-12 lg:items-start lg:gap-6">
        <div className="lg:col-span-6">{scanPanel}</div>
        <div className="space-y-6 lg:col-span-6">
          {textPanel}
          {detailsPanel}
        </div>
      </div>
    </div>
  );
}
