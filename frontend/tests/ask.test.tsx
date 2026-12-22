import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import AskPage from "@/app/ask/page";
import { AskPanel } from "@/components/chat/AskPanel";
import type { AskQuestionResponse } from "@/lib/answers";

const GROUNDED_ANSWER_RESPONSE: AskQuestionResponse = {
  question: "Apa fardhu wudhu menurut mazhab Syafi'i?",
  detected_language: "id",
  madhhab_filter: "shafii",
  include_all_madhhabs: false,
  status: "answered",
  confidence_level: "high",
  answer_indonesian:
    "Menurut mazhab Syafi'i berdasarkan rujukan terverifikasi, fardhu wudhu mencakup niat dan membasuh wajah.",
  answer_arabic: "فروض الوضوء في المذهب الشافعي تشمل النية وغسل الوجه.",
  claims: [
    {
      statement: "Niat dan membasuh wajah termasuk fardhu wudhu dalam mazhab Syafi'i.",
      cited_passage_ids: ["passage-shafii-101"],
      madhhab: "shafii",
      verified: true,
    },
  ],
  citations: [
    {
      passage_id: "passage-shafii-101",
      original_arabic_text: "فروض الوضوء ستة أشياء النية وغسل الوجه",
      indonesian_translation: "Fardhu wudhu ada enam perkara: niat dan membasuh wajah.",
      translation_verified: true,
      madhhab: "shafii",
      source_name: "Curated Shafi'i Corpus",
      book_title_arabic: "متن الغاية والتقريب",
      book_title_latin: "Matn al-Ghayah wa al-Taqrib",
      edition_identifier: "ed-2024",
      volume_number: 1,
      printed_page_labels: ["14"],
      locator_value: "Kitab al-Taharah",
      living_reference_path: "/references/passage-shafii-101",
    },
  ],
  ikhtilaf_detected: false,
  madhhabs_represented: ["shafii"],
  citation_coverage: 1.0,
  requires_scholar_escalation: false,
  escalation_notice: null,
  disclaimer:
    "Ky.ai adalah asisten referensi edukatif berbasis sumber terkurasi dan bukan mufti atau lembaga fatwa.",
  abstention_reason: null,
  stage_timings_ms: { retrieval_ms: 12.1, generation_ms: 180.0, total_ms: 195.4 },
};

const HIGH_STAKES_IKHTILAF_RESPONSE: AskQuestionResponse = {
  question: "Bagaimana hukum talak tiga sekaligus menurut empat mazhab?",
  detected_language: "id",
  madhhab_filter: null,
  include_all_madhhabs: true,
  status: "answered",
  confidence_level: "medium",
  answer_indonesian:
    "Terdapat pembahasan lintas mazhab mengenai talak. Rincian disajikan terpisah sesuai masing-masing mazhab.",
  answer_arabic: null,
  claims: [
    {
      statement: "Pandangan mazhab Syafi'i dan Hanafi tercatat secara terpisah.",
      cited_passage_ids: ["passage-shafii-201", "passage-hanafi-202"],
      madhhab: "comparative",
      verified: true,
    },
  ],
  citations: [
    {
      passage_id: "passage-shafii-201",
      original_arabic_text: "نص فقهي شافعي اختباري حول الطلاق",
      indonesian_translation: null,
      translation_verified: false,
      madhhab: "shafii",
      source_name: "Curated Shafi'i Corpus",
      book_title_arabic: null,
      book_title_latin: "Synthetic Shafi'i Compendium",
      edition_identifier: "ed-1",
      volume_number: 2,
      printed_page_labels: ["88"],
      locator_value: null,
      living_reference_path: "/references/passage-shafii-201",
    },
    {
      passage_id: "passage-hanafi-202",
      original_arabic_text: "نص فقهي حنفي اختباري حول الطلاق",
      indonesian_translation: null,
      translation_verified: false,
      madhhab: "hanafi",
      source_name: "Curated Hanafi Corpus",
      book_title_arabic: null,
      book_title_latin: "Synthetic Hanafi Compendium",
      edition_identifier: "ed-1",
      volume_number: 3,
      printed_page_labels: ["102"],
      locator_value: null,
      living_reference_path: "/references/passage-hanafi-202",
    },
  ],
  ikhtilaf_detected: true,
  madhhabs_represented: ["shafii", "hanafi"],
  citation_coverage: 1.0,
  requires_scholar_escalation: true,
  escalation_notice:
    "Masalah talak/perceraian memerlukan konsultasi langsung dengan ulama atau pengadilan agama yang berwenang.",
  disclaimer:
    "Ky.ai adalah asisten referensi edukatif berbasis sumber terkurasi dan bukan mufti atau lembaga fatwa.",
  abstention_reason: null,
  stage_timings_ms: { retrieval_ms: 10.0, generation_ms: 150.0, total_ms: 162.0 },
};

const ABSTAINED_RESPONSE: AskQuestionResponse = {
  question: "Pertanyaan tanpa sumber terverifikasi",
  detected_language: "id",
  madhhab_filter: "shafii",
  include_all_madhhabs: false,
  status: "abstained",
  confidence_level: "none",
  answer_indonesian: null,
  answer_arabic: null,
  claims: [],
  citations: [],
  ikhtilaf_detected: false,
  madhhabs_represented: [],
  citation_coverage: 0,
  requires_scholar_escalation: false,
  escalation_notice: null,
  disclaimer:
    "Ky.ai adalah asisten referensi edukatif berbasis sumber terkurasi dan bukan mufti atau lembaga fatwa.",
  abstention_reason:
    "Belum ditemukan rujukan terverifikasi yang cukup dalam korpus untuk menjawab pertanyaan ini secara akurat.",
  stage_timings_ms: { retrieval_ms: 5.0, total_ms: 5.2 },
};

function mockFetchSequence(responses: Array<{ payload: unknown; ok?: boolean; status?: number }>) {
  let index = 0;
  return vi.spyOn(globalThis, "fetch").mockImplementation(async () => {
    const item = responses[Math.min(index, responses.length - 1)];
    index += 1;
    return {
      ok: item.ok ?? true,
      status: item.status ?? 200,
      json: async () => item.payload,
    } as Response;
  });
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("Sprint 7 Grounded AI Q&A UI", () => {
  it("submits a grounded question (Shafi'i default), expands verbatim RTL Arabic citation, and links directly to Living Reference", async () => {
    const fetchSpy = mockFetchSequence([{ payload: GROUNDED_ANSWER_RESPONSE }]);

    render(<AskPage />);

    const madhhabSelect = screen.getByLabelText("Madhhab Scope") as HTMLSelectElement;
    expect(madhhabSelect.value).toBe("shafii");

    const input = screen.getByLabelText(/Ask a Question/i);
    fireEvent.change(input, { target: { value: "Apa fardhu wudhu menurut mazhab Syafi'i?" } });
    fireEvent.click(screen.getByRole("button", { name: "Ask Ky.ai" }));

    await waitFor(() => {
      expect(screen.getByTestId("answer-turn-1")).toBeInTheDocument();
    });

    const [url, init] = fetchSpy.mock.calls[0];
    expect(String(url)).toMatch(/\/api\/v1\/answers\/ask$/);
    expect(init?.method).toBe("POST");
    expect(JSON.parse(String(init?.body))).toEqual({
      question: "Apa fardhu wudhu menurut mazhab Syafi'i?",
      madhhab: "shafii",
      include_all_madhhabs: false,
      language_preference: "auto",
    });

    expect(
      screen.getByText(/fardhu wudhu mencakup niat dan membasuh wajah/i),
    ).toBeInTheDocument();

    // Citation card: expandable verbatim RTL Arabic + direct Living Reference link
    const citationCard = screen.getByTestId("citation-card-passage-shafii-101");
    expect(
      within(citationCard).queryByTestId("citation-expanded-passage-shafii-101"),
    ).not.toBeInTheDocument();

    fireEvent.click(within(citationCard).getByRole("button", { name: "Show Verbatim Arabic" }));

    const arabicEl = within(citationCard).getByTestId("citation-arabic-passage-shafii-101");
    expect(arabicEl).toHaveAttribute("dir", "rtl");
    expect(arabicEl).toHaveAttribute("lang", "ar");
    expect(arabicEl).toHaveClass("font-arabic");
    expect(
      within(citationCard).getByText("Fardhu wudhu ada enam perkara: niat dan membasuh wajah."),
    ).toBeInTheDocument();

    const refLink = within(citationCard).getByRole("link", { name: /Open Living Reference/i });
    expect(refLink).toHaveAttribute("href", "/references/passage-shafii-101");
  });

  it("renders high-stakes scholar escalation banner, cross-madhhab ikhtilaf notice, and preserves multi-turn conversation history", async () => {
    const fetchSpy = mockFetchSequence([
      { payload: GROUNDED_ANSWER_RESPONSE },
      { payload: HIGH_STAKES_IKHTILAF_RESPONSE },
    ]);

    render(<AskPanel />);

    // Turn 1
    fireEvent.change(screen.getByLabelText(/Ask a Question/i), {
      target: { value: "Apa fardhu wudhu menurut mazhab Syafi'i?" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Ask Ky.ai" }));
    await waitFor(() => {
      expect(screen.getByTestId("answer-turn-1")).toBeInTheDocument();
    });

    // Turn 2: switch to All Madhhabs and ask high-stakes question
    fireEvent.change(screen.getByLabelText("Madhhab Scope"), { target: { value: "all" } });
    fireEvent.change(screen.getByLabelText(/Ask a Question/i), {
      target: { value: "Bagaimana hukum talak tiga sekaligus menurut empat mazhab?" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Ask Ky.ai" }));

    await waitFor(() => {
      expect(screen.getByTestId("answer-turn-2")).toBeInTheDocument();
    });

    // Both turns remain visible in session history
    expect(screen.getByTestId("answer-turn-1")).toBeInTheDocument();
    expect(screen.getByTestId("answer-turn-2")).toBeInTheDocument();

    const [, init2] = fetchSpy.mock.calls[1];
    expect(JSON.parse(String(init2?.body))).toEqual({
      question: "Bagaimana hukum talak tiga sekaligus menurut empat mazhab?",
      madhhab: "all",
      include_all_madhhabs: true,
      language_preference: "auto",
    });

    const turn2 = screen.getByTestId("answer-turn-2");
    expect(within(turn2).getByTestId("scholar-escalation-banner")).toHaveTextContent(
      /konsultasi langsung dengan ulama/i,
    );
    expect(within(turn2).getByTestId("ikhtilaf-notice")).toHaveTextContent(/Shafi'i, Hanafi/i);
  });

  it("renders honest abstention state when evidence is insufficient", async () => {
    mockFetchSequence([{ payload: ABSTAINED_RESPONSE }]);

    render(<AskPanel />);

    fireEvent.change(screen.getByLabelText(/Ask a Question/i), {
      target: { value: "Pertanyaan tanpa sumber terverifikasi" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Ask Ky.ai" }));

    await waitFor(() => {
      expect(screen.getByTestId("abstention-body")).toBeInTheDocument();
    });

    expect(screen.getByTestId("answer-status-badge")).toHaveTextContent("Abstained");
    expect(
      screen.getByText(/Belum ditemukan rujukan terverifikasi yang cukup/i),
    ).toBeInTheDocument();
  });

  it("renders accessible error alert when the answers API fails", async () => {
    mockFetchSequence([
      { payload: { detail: "Answer engine temporarily unavailable" }, ok: false, status: 503 },
    ]);

    render(<AskPanel />);

    fireEvent.change(screen.getByLabelText(/Ask a Question/i), {
      target: { value: "Apa hukum wudhu?" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Ask Ky.ai" }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toBeInTheDocument();
    });

    expect(screen.getByText("Unable to generate grounded answer")).toBeInTheDocument();
    expect(screen.getByText("Answer engine temporarily unavailable")).toBeInTheDocument();
  });
});
