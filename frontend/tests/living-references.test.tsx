import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { LivingReferenceViewer } from "@/components/references/LivingReferenceViewer";
import type { LivingReferenceData, ReferenceContextData } from "@/lib/references";

const SYNTHETIC_REFERENCE: LivingReferenceData = {
  passage_id: "passage-main",
  original_arabic_text: "نص اختباري عربي للتحقق من العرض الصحيح",
  indonesian_translation: "Teks terjemahan sintetis terverifikasi untuk pengujian.",
  language: "ar",
  madhhab: "shafii",
  content_hash: "abc123",
  bibliographic: {
    source_id: "src-1",
    source_name: "Synthetic Test Corpus",
    source_type: "classical_book",
    institution_or_publisher: "Synthetic Press",
    madhhab: "shafii",
    book_id: "book-1",
    title_arabic: "كتاب اختباري",
    title_latin: "Synthetic Test Book",
    author_arabic: "المؤلف الاختباري",
    author_latin: "Synthetic Author",
    edition_id: "ed-1",
    edition_identifier: "ed-2025",
    publisher: "Synthetic Press",
    publication_year: 2025,
    volume_id: "vol-1",
    volume_number: 1,
    printed_page_labels: ["10", "11"],
    locator_type: null,
    locator_value: null,
  },
  verification: {
    source_metadata_verified: true,
    arabic_transcription_verified: true,
    translation_verified: true,
    scholarly_attribution_verified: false,
    license_approved: true,
  },
  pages: [
    {
      id: "page-10",
      edition_id: "ed-1",
      volume_id: "vol-1",
      page_number: 10,
      printed_page_label: "10",
      page_order: 1,
      sequence_on_page: 1,
      asset: {
        asset_type: "image",
        url: "https://assets.example.org/synthetic/p10.webp",
        expires_at: null,
        mime_type: "image/webp",
        width: 1200,
        height: 1800,
        checksum_sha256: null,
        available: true,
      },
      anchors: [
        {
          id: "anchor-1",
          passage_page_id: "pp-1",
          page_id: "page-10",
          passage_id: "passage-main",
          coordinate_system: "normalized_0_1",
          x: 0.1,
          y: 0.2,
          width: 0.7,
          height: 0.15,
          polygon_coordinates: null,
        },
      ],
    },
    {
      id: "page-11",
      edition_id: "ed-1",
      volume_id: "vol-1",
      page_number: 11,
      printed_page_label: "11",
      page_order: 2,
      sequence_on_page: 1,
      asset: null,
      anchors: [],
    },
  ],
  previous_passage_id: "passage-prev",
  next_passage_id: "passage-next",
};

const SYNTHETIC_CONTEXT: ReferenceContextData = {
  passage_id: "passage-main",
  previous_passages: [
    {
      id: "passage-prev",
      original_arabic_text: "سياق سابق اختباري",
      indonesian_translation: null,
      translation_verified: false,
      language: "ar",
      madhhab: "shafii",
      page_id: "page-10",
      printed_page_label: "10",
      sequence_on_page: 1,
      relation: "previous",
    },
  ],
  current_passage: {
    id: "passage-main",
    original_arabic_text: SYNTHETIC_REFERENCE.original_arabic_text,
    indonesian_translation: SYNTHETIC_REFERENCE.indonesian_translation,
    translation_verified: true,
    language: "ar",
    madhhab: "shafii",
    page_id: "page-10",
    printed_page_label: "10",
    sequence_on_page: 2,
    relation: "current",
  },
  next_passages: [
    {
      id: "passage-next",
      original_arabic_text: "سياق لاحق اختباري",
      indonesian_translation: null,
      translation_verified: false,
      language: "ar",
      madhhab: "shafii",
      page_id: "page-11",
      printed_page_label: "11",
      sequence_on_page: 1,
      relation: "next",
    },
  ],
};

describe("LivingReferenceViewer", () => {
  it("renders RTL Arabic text, distinct verification breakdown, and translation toggle", () => {
    render(
      <LivingReferenceViewer reference={SYNTHETIC_REFERENCE} context={SYNTHETIC_CONTEXT} />,
    );

    const arabicNodes = screen.getAllByTestId("arabic-original-text");
    expect(arabicNodes[0]).toHaveAttribute("dir", "rtl");
    expect(arabicNodes[0]).toHaveAttribute("lang", "ar");

    // Translation hidden by default, shown on toggle
    expect(screen.queryByTestId("indonesian-translation-box")).not.toBeInTheDocument();
    const toggles = screen.getAllByRole("switch");
    fireEvent.click(toggles[0]);
    expect(
      screen.getByText("Teks terjemahan sintetis terverifikasi untuk pengujian."),
    ).toBeInTheDocument();

    // All 5 distinct verification labels rendered separately
    expect(screen.getAllByText("Judul, pengarang & halaman sudah benar").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Teks Arab sama persis dengan kitab").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Terjemahan sudah benar").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Isi hukum & penisbatan sudah diperiksa ulama").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Boleh ditampilkan ke publik").length).toBeGreaterThan(0);
  });

  it("supports synchronized highlight selection, multi-page navigation, and missing asset/anchor states", () => {
    render(
      <LivingReferenceViewer reference={SYNTHETIC_REFERENCE} context={SYNTHETIC_CONTEXT} />,
    );

    // Clicking scan highlight keeps it active
    const anchorBtns = screen.getAllByTestId("scan-anchor-anchor-1");
    fireEvent.click(anchorBtns[0]);
    expect(anchorBtns[0]).toHaveAttribute("aria-pressed", "true");

    // Navigate to Page 2 (which has missing scan asset & missing anchor)
    const nextButtons = screen.getAllByRole("button", { name: "Halaman berikutnya" });
    fireEvent.click(nextButtons[0]);

    expect(screen.getAllByText("Halaman 2 dari 2").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Scan halaman belum tersedia").length).toBeGreaterThan(0);
    expect(
      screen.getAllByText("Belum ada penanda letak kutipan pada halaman ini.")
        .length,
    ).toBeGreaterThan(0);
  });

  it("switches mobile segmented tabs between Scan, Digital Text, and Details", () => {
    render(
      <LivingReferenceViewer reference={SYNTHETIC_REFERENCE} context={SYNTHETIC_CONTEXT} />,
    );

    const textTab = screen.getByRole("tab", { name: "Teks" });
    fireEvent.click(textTab);
    expect(textTab).toHaveAttribute("aria-selected", "true");

    const detailsTab = screen.getByRole("tab", { name: "Keterangan" });
    fireEvent.click(detailsTab);
    expect(detailsTab).toHaveAttribute("aria-selected", "true");
  });
});
