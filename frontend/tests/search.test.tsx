import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import SearchPage from "@/app/search/page";
import { SearchPanel } from "@/components/search/SearchPanel";
import type { RetrievalSearchResponse } from "@/lib/retrieval";

const VERIFIED_RESULT_RESPONSE: RetrievalSearchResponse = {
  query: {
    raw_query: "syarat sah wudhu",
    detected_language: "id",
    is_exact_phrase: false,
  },
  madhhab_filter: "shafii",
  include_all_madhhabs: false,
  evidence_status: "sufficient",
  config_version: "sprint5-v1",
  total_returned: 2,
  no_evidence_message: null,
  stage_timings_ms: { lexical_ms: 8.2, semantic_ms: 14.5, total_ms: 23.1 },
  results: [
    {
      passage_id: "passage-shafii-1",
      final_score: 0.912,
      rrf_score: 0.032,
      lexical_score: 0.85,
      semantic_similarity: 0.88,
      retrieval_methods: ["lexical", "semantic"],
      lexical_match_types: ["indonesian_tsvector"],
      original_arabic_text: "فروض الوضوء ستة أشياء النية وغسل الوجه",
      indonesian_translation:
        "Fardhu wudhu ada enam perkara: niat dan membasuh wajah.",
      verification: {
        source_metadata_verified: true,
        arabic_transcription_verified: true,
        translation_verified: true,
        scholarly_attribution_verified: true,
        license_approved: true,
      },
      madhhab: "shafii",
      source_name: "Curated Shafi'i Fiqh Corpus",
      source_type: "classical_book",
      book_title_arabic: "متن الغاية والتقريب",
      book_title_latin: "Matn al-Ghayah wa al-Taqrib",
      edition_identifier: "ed-2024",
      volume_number: 1,
      printed_page_labels: ["14"],
      locator_type: "chapter",
      locator_value: "Kitab al-Taharah",
      previous_passage_id: null,
      next_passage_id: "passage-shafii-2",
      living_reference_path: "/references/passage-shafii-1",
      review_level: "scholar_reviewed",
    },
    {
      passage_id: "passage-shafii-2",
      final_score: 0.741,
      rrf_score: 0.021,
      lexical_score: 0.65,
      semantic_similarity: null,
      retrieval_methods: ["lexical"],
      lexical_match_types: ["trigram"],
      original_arabic_text: "ويشترط لصحة الوضوء الإسلام والتمييز",
      indonesian_translation: "Unverified draft translation that must not be shown.",
      verification: {
        source_metadata_verified: true,
        arabic_transcription_verified: true,
        translation_verified: false,
        scholarly_attribution_verified: false,
        license_approved: true,
      },
      madhhab: "shafii",
      source_name: "Curated Shafi'i Fiqh Corpus",
      source_type: "classical_book",
      book_title_arabic: "فتح القريب المجيب",
      book_title_latin: "Fath al-Qarib al-Mujib",
      edition_identifier: "ed-2023",
      volume_number: 1,
      printed_page_labels: ["22", "23"],
      locator_type: null,
      locator_value: null,
      previous_passage_id: "passage-shafii-1",
      next_passage_id: null,
      living_reference_path: "/references/passage-shafii-2",
    },
  ],
};

const ARABIC_ALL_MADHHAB_RESPONSE: RetrievalSearchResponse = {
  query: {
    raw_query: "النية في الوضوء",
    detected_language: "ar",
    is_exact_phrase: false,
  },
  madhhab_filter: null,
  include_all_madhhabs: true,
  evidence_status: "sufficient",
  config_version: "sprint5-v1",
  total_returned: 1,
  no_evidence_message: null,
  stage_timings_ms: { lexical_ms: 5.1, total_ms: 6.0 },
  results: [
    {
      passage_id: "passage-hanafi-1",
      final_score: 0.875,
      rrf_score: 0.03,
      lexical_score: 0.875,
      semantic_similarity: null,
      retrieval_methods: ["lexical"],
      lexical_match_types: ["arabic_normalized"],
      original_arabic_text: "النية في الوضوء سنة عند الحنفية",
      indonesian_translation: null,
      verification: {
        source_metadata_verified: true,
        arabic_transcription_verified: true,
        translation_verified: false,
        scholarly_attribution_verified: true,
        license_approved: true,
      },
      madhhab: "hanafi",
      source_name: "Curated Hanafi Corpus",
      source_type: "classical_book",
      book_title_arabic: "مختصر القدوري",
      book_title_latin: "Mukhtasar al-Quduri",
      edition_identifier: "ed-2022",
      volume_number: 1,
      printed_page_labels: ["9"],
      locator_type: null,
      locator_value: null,
      previous_passage_id: null,
      next_passage_id: null,
      living_reference_path: "/references/passage-hanafi-1",
    },
  ],
};

const NO_EVIDENCE_RESPONSE: RetrievalSearchResponse = {
  query: {
    raw_query: "topik tidak ada dalam korpus",
    detected_language: "id",
    is_exact_phrase: false,
  },
  madhhab_filter: "shafii",
  include_all_madhhabs: false,
  evidence_status: "insufficient_evidence",
  config_version: "sprint5-v1",
  total_returned: 0,
  no_evidence_message:
    "No verified passages met the evidence threshold for this query in the Shafi'i corpus.",
  stage_timings_ms: { lexical_ms: 4.0, total_ms: 4.5 },
  results: [],
};

function mockFetchJson(payload: unknown, ok = true, status = 200) {
  return vi.spyOn(globalThis, "fetch").mockResolvedValue({
    ok,
    status,
    json: async () => payload,
  } as Response);
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("Sprint 5 Evidence Search UI", () => {
  it("defaults madhhab selector to Shafi'i and submits an Indonesian query with ranked cards, distinct verification badges, verified-only translation, and Living Reference links", async () => {
    const fetchSpy = mockFetchJson(VERIFIED_RESULT_RESPONSE);

    render(<SearchPage />);

    const madhhabSelect = screen.getByLabelText("Madzhab") as HTMLSelectElement;
    expect(madhhabSelect.value).toBe("shafii");

    const input = screen.getByLabelText(/Kata kunci/i) as HTMLInputElement;
    expect(input).toHaveAttribute("dir", "ltr");

    fireEvent.change(input, { target: { value: "syarat sah wudhu" } });
    fireEvent.click(screen.getByRole("button", { name: "Cari" }));

    await waitFor(() => {
      expect(screen.getByTestId("evidence-card-passage-shafii-1")).toBeInTheDocument();
    });

    // Verify POST request body
    expect(fetchSpy).toHaveBeenCalledTimes(1);
    const [url, init] = fetchSpy.mock.calls[0];
    expect(String(url)).toMatch(/\/api\/v1\/retrieval\/search$/);
    expect(init?.method).toBe("POST");
    expect(JSON.parse(String(init?.body))).toEqual({
      query: "syarat sah wudhu",
      madhhab: "shafii",
      include_all_madhhabs: false,
      language_preference: "auto",
    });

    // First card: Arabic RTL, verified Indonesian translation, distinct verification badges, direct Living Reference link
    const firstCard = screen.getByTestId("evidence-card-passage-shafii-1");
    const arabic1 = within(firstCard).getByTestId("evidence-arabic-passage-shafii-1");
    expect(arabic1).toHaveAttribute("dir", "rtl");
    expect(arabic1).toHaveAttribute("lang", "ar");
    expect(arabic1).toHaveClass("font-arabic");

    expect(
      within(firstCard).getByText(
        "Fardhu wudhu ada enam perkara: niat dan membasuh wajah.",
      ),
    ).toBeInTheDocument();

    const badges1 = within(firstCard).getByTestId("verification-badges-passage-shafii-1");
    expect(within(badges1).getByText("Judul, pengarang & halaman:")).toBeInTheDocument();
    expect(within(badges1).getByText("Teks Arab sama dengan kitab:")).toBeInTheDocument();
    expect(within(badges1).getByText("Terjemahan:")).toBeInTheDocument();
    expect(within(badges1).getByText("Isi hukum & penisbatan:")).toBeInTheDocument();
    expect(within(badges1).getByText("Izin tampil publik:")).toBeInTheDocument();

    // Source type label in plain Indonesian; review badge only when the API sends it.
    expect(within(firstCard).getByTestId("source-type-badge-passage-shafii-1")).toHaveTextContent("Kitab");
    expect(within(firstCard).getByTestId("review-level-badge-passage-shafii-1")).toHaveTextContent(
      "Diperiksa ulama",
    );

    const link1 = within(firstCard).getByRole("link", { name: /Lihat halaman kitab/i });
    expect(link1).toHaveAttribute("href", "/references/passage-shafii-1");

    // Second card: translation_verified=false MUST hide unverified draft text and show honest message
    const secondCard = screen.getByTestId("evidence-card-passage-shafii-2");
    expect(
      within(secondCard).queryByText("Unverified draft translation that must not be shown."),
    ).not.toBeInTheDocument();
    expect(within(secondCard).getByText("Terjemahan yang sudah diperiksa belum tersedia")).toBeInTheDocument();

    expect(within(secondCard).queryByTestId("review-level-badge-passage-shafii-2")).not.toBeInTheDocument();

    const link2 = within(secondCard).getByRole("link", { name: /Lihat halaman kitab/i });
    expect(link2).toHaveAttribute("href", "/references/passage-shafii-2");
  });

  it("supports Arabic RTL query input and cross-madhhab switch to All Madhhabs", async () => {
    const fetchSpy = mockFetchJson(ARABIC_ALL_MADHHAB_RESPONSE);

    render(<SearchPanel />);

    const input = screen.getByLabelText(/Kata kunci/i) as HTMLInputElement;
    fireEvent.change(input, { target: { value: "النية في الوضوء" } });
    expect(input).toHaveAttribute("dir", "rtl");
    expect(input).toHaveAttribute("lang", "ar");

    const madhhabSelect = screen.getByLabelText("Madzhab");
    fireEvent.change(madhhabSelect, { target: { value: "all" } });

    const languageSelect = screen.getByLabelText("Bahasa");
    fireEvent.change(languageSelect, { target: { value: "ar" } });

    fireEvent.click(screen.getByRole("button", { name: "Cari" }));

    await waitFor(() => {
      expect(screen.getByTestId("evidence-card-passage-hanafi-1")).toBeInTheDocument();
    });

    const [, init] = fetchSpy.mock.calls[0];
    expect(JSON.parse(String(init?.body))).toEqual({
      query: "النية في الوضوء",
      madhhab: "all",
      include_all_madhhabs: true,
      language_preference: "ar",
    });

    const card = screen.getByTestId("evidence-card-passage-hanafi-1");
    expect(within(card).getByTestId("madhhab-badge-passage-hanafi-1")).toHaveTextContent("Hanafi");
    expect(within(card).getByRole("link", { name: /Lihat halaman kitab/i })).toHaveAttribute(
      "href",
      "/references/passage-hanafi-1",
    );
  });

  it("renders an honest no-evidence abstention state when evidence is insufficient", async () => {
    mockFetchJson(NO_EVIDENCE_RESPONSE);

    render(<SearchPanel />);

    fireEvent.change(screen.getByLabelText(/Kata kunci/i), {
      target: { value: "topik tidak ada dalam korpus" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Cari" }));

    await waitFor(() => {
      expect(screen.getByTestId("no-evidence-state")).toBeInTheDocument();
    });

    expect(screen.getByText("Belum ditemukan rujukan yang cukup")).toBeInTheDocument();
    expect(
      screen.getByText(
        "No verified passages met the evidence threshold for this query in the Shafi'i corpus.",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Cari di semua madzhab" }),
    ).toBeInTheDocument();
  });

  it("renders an accessible error state when the retrieval API fails", async () => {
    mockFetchJson({ detail: "Retrieval service temporarily unavailable" }, false, 503);

    render(<SearchPanel />);

    fireEvent.change(screen.getByLabelText(/Kata kunci/i), {
      target: { value: "wudhu" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Cari" }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toBeInTheDocument();
    });

    expect(screen.getByText("Maaf, pencarian belum berhasil")).toBeInTheDocument();
    expect(screen.getByText("Retrieval service temporarily unavailable")).toBeInTheDocument();
  });
});
