"use client";

import { useState } from "react";

import type { PublicAnchor, PublicReferencePage } from "@/lib/references";

interface ScanViewerPanelProps {
  pages: PublicReferencePage[];
  activePageIndex: number;
  activePassageId: string;
  activeAnchorId: string | null;
  onSelectPageIndex: (index: number) => void;
  onSelectAnchor: (anchor: PublicAnchor) => void;
}

const MIN_ZOOM = 0.75;
const MAX_ZOOM = 2.5;
const ZOOM_STEP = 0.25;

export function ScanViewerPanel({
  pages,
  activePageIndex,
  activePassageId,
  activeAnchorId,
  onSelectPageIndex,
  onSelectAnchor,
}: ScanViewerPanelProps) {
  const [zoom, setZoom] = useState<number>(1);
  const [pan, setPan] = useState<{ x: number; y: number }>({ x: 0, y: 0 });
  const [dragging, setDragging] = useState(false);
  const [dragOrigin, setDragOrigin] = useState<{ x: number; y: number }>({ x: 0, y: 0 });

  const currentPage = pages[activePageIndex] ?? null;
  const asset = currentPage?.asset ?? null;
  const hasDisplayableScan = Boolean(asset?.available && asset.url && asset.asset_type === "image");
  const aspectRatio =
    asset?.width && asset?.height ? `${asset.width} / ${asset.height}` : "3 / 4";

  const handleResetView = () => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  };

  const handlePageChange = (nextIndex: number) => {
    if (nextIndex >= 0 && nextIndex < pages.length) {
      onSelectPageIndex(nextIndex);
      setPan({ x: 0, y: 0 });
    }
  };

  return (
    <section
      aria-label="Original Scanned Page Viewer"
      className="flex flex-col rounded-xl border border-[var(--surface-border)] bg-[var(--surface-paper)]"
    >
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--surface-border)] px-4 py-3">
        <div className="flex items-center gap-2">
          <span className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-primary)]">
            Scanned Page
          </span>
          {currentPage && (
            <span className="rounded bg-[var(--surface-subtle)] px-2 py-0.5 text-xs text-[var(--ink-secondary)]">
              Printed p. {currentPage.printed_page_label ?? currentPage.page_number}
            </span>
          )}
        </div>

        <div className="flex items-center gap-1.5" role="group" aria-label="Zoom controls">
          <button
            type="button"
            onClick={() => setZoom((z) => Math.max(MIN_ZOOM, Number((z - ZOOM_STEP).toFixed(2))))}
            disabled={zoom <= MIN_ZOOM}
            className="rounded border border-[var(--surface-border)] bg-white px-2 py-1 text-xs font-medium text-[var(--ink-primary)] disabled:opacity-40"
            aria-label="Zoom out"
          >
            −
          </button>
          <span className="min-w-12 text-center font-mono text-xs text-[var(--ink-secondary)]">
            {Math.round(zoom * 100)}%
          </span>
          <button
            type="button"
            onClick={() => setZoom((z) => Math.min(MAX_ZOOM, Number((z + ZOOM_STEP).toFixed(2))))}
            disabled={zoom >= MAX_ZOOM}
            className="rounded border border-[var(--surface-border)] bg-white px-2 py-1 text-xs font-medium text-[var(--ink-primary)] disabled:opacity-40"
            aria-label="Zoom in"
          >
            +
          </button>
          <button
            type="button"
            onClick={handleResetView}
            className="rounded border border-[var(--surface-border)] bg-white px-2 py-1 text-xs text-[var(--ink-secondary)]"
          >
            Reset
          </button>
        </div>
      </div>

      {/* Viewport */}
      <div
        className="relative overflow-hidden bg-[var(--surface-subtle)] p-4"
        onPointerDown={(e) => {
          if (zoom <= 1) return;
          setDragging(true);
          setDragOrigin({ x: e.clientX - pan.x, y: e.clientY - pan.y });
        }}
        onPointerMove={(e) => {
          if (!dragging) return;
          setPan({ x: e.clientX - dragOrigin.x, y: e.clientY - dragOrigin.y });
        }}
        onPointerUp={() => setDragging(false)}
        onPointerLeave={() => setDragging(false)}
      >
        {!currentPage ? (
          <div className="flex min-h-72 items-center justify-center rounded-lg border border-dashed border-[var(--surface-border)] bg-[var(--surface-card)] p-6 text-center">
            <p className="max-w-sm text-sm text-[var(--ink-secondary)]">
              This source does not use printed book pages (e.g., institutional fatwa or digital
              document). Refer to the digital text and bibliographic locator.
            </p>
          </div>
        ) : !hasDisplayableScan ? (
          <div className="flex min-h-72 flex-col items-center justify-center gap-2 rounded-lg border border-dashed border-[var(--surface-border)] bg-[var(--surface-card)] p-6 text-center">
            <p className="text-sm font-medium text-[var(--ink-primary)]">
              Scanned page image unavailable
            </p>
            <p className="max-w-sm text-xs leading-relaxed text-[var(--ink-secondary)]">
              No publicly licensed scanned asset is configured for printed page{" "}
              {currentPage.printed_page_label ?? currentPage.page_number}. The verified digital text
              remains available alongside bibliographic provenance.
            </p>
          </div>
        ) : (
          <div className="mx-auto max-w-xl overflow-hidden rounded-lg border border-[var(--surface-border)] bg-white shadow-xs">
            {/* Synchronized transform container so overlays scale & pan identically with the scan */}
            <div
              data-testid="scan-transform-canvas"
              style={{
                aspectRatio,
                transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
                transformOrigin: "center top",
              }}
              className="relative w-full select-none transition-transform duration-150"
            >
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={asset?.url ?? ""}
                alt={`Scanned book page ${currentPage.printed_page_label ?? currentPage.page_number}`}
                className="h-full w-full object-contain"
                draggable={false}
              />

              {/* Normalized [0, 1] highlight overlays */}
              {currentPage.anchors.map((anchor, idx) => {
                if (anchor.coordinate_system !== "normalized_0_1") {
                  return null;
                }
                const isSelected =
                  activeAnchorId === anchor.id ||
                  (activeAnchorId === null && anchor.passage_id === activePassageId);

                return (
                  <button
                    key={anchor.id}
                    type="button"
                    data-testid={`scan-anchor-${anchor.id}`}
                    aria-label={`Highlight region ${idx + 1} for cited passage`}
                    aria-pressed={isSelected}
                    onClick={(e) => {
                      e.stopPropagation();
                      onSelectAnchor(anchor);
                    }}
                    style={{
                      left: `${anchor.x * 100}%`,
                      top: `${anchor.y * 100}%`,
                      width: `${anchor.width * 100}%`,
                      height: `${anchor.height * 100}%`,
                      backgroundColor: isSelected
                        ? "var(--highlight-fill-active)"
                        : "var(--highlight-fill)",
                      borderColor: "var(--highlight-stroke)",
                    }}
                    className={`absolute cursor-pointer rounded-xs border transition-colors ${
                      isSelected ? "border-2 ring-2 ring-amber-600/30" : "border"
                    }`}
                  />
                );
              })}
            </div>
          </div>
        )}
      </div>

      {/* Anchor honesty notice + Multi-page navigation */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--surface-border)] px-4 py-3 text-xs">
        <div className="text-[var(--ink-secondary)]">
          {currentPage && currentPage.anchors.length === 0 ? (
            <span>No verified visual highlight anchor is available for this page yet.</span>
          ) : currentPage ? (
            <span>
              {currentPage.anchors.length} verified highlight{" "}
              {currentPage.anchors.length === 1 ? "region" : "regions"} on this page
            </span>
          ) : null}
        </div>

        {pages.length > 1 && (
          <nav aria-label="Multi-page passage navigation" className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => handlePageChange(activePageIndex - 1)}
              disabled={activePageIndex <= 0}
              className="rounded border border-[var(--surface-border)] bg-white px-2.5 py-1 font-medium text-[var(--ink-primary)] disabled:opacity-40"
            >
              Previous Page
            </button>
            <span className="font-mono text-[var(--ink-secondary)]">
              Page {activePageIndex + 1} of {pages.length}
            </span>
            <button
              type="button"
              onClick={() => handlePageChange(activePageIndex + 1)}
              disabled={activePageIndex >= pages.length - 1}
              className="rounded border border-[var(--surface-border)] bg-white px-2.5 py-1 font-medium text-[var(--ink-primary)] disabled:opacity-40"
            >
              Next Page
            </button>
          </nav>
        )}
      </div>
    </section>
  );
}
