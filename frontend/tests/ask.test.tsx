import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import AskPage from "@/app/ask/page";
import { AnswerCard } from "@/components/chat/AnswerCard";
import { AskPanel, CHAT_STORAGE_KEY } from "@/components/chat/AskPanel";
import {
  MAX_HISTORY_TURNS,
  MAX_HISTORY_TURN_CHARS,
  buildHistoryPayload,
  type AskQuestionResponse,
} from "@/lib/answers";

// --- Fixtures -------------------------------------------------------------

/** Old-backend response: no answer_mode / evidence_label / model_info etc. */
const LEGACY_GROUNDED_RESPONSE: AskQuestionResponse = {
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
      original_arabic_text: "فُرُوضُ الوُضُوءِ سِتَّةُ أَشْيَاءَ النِّيَّةُ وَغَسْلُ الوَجْهِ",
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

const NEW_GROUNDED_RESPONSE: AskQuestionResponse = {
  ...LEGACY_GROUNDED_RESPONSE,
  answer_mode: "evidence_grounded",
  question_type: "ruling",
  evidence_label: {
    level: "kitab_diperiksa_ulama",
    text: "Jawaban berdasarkan 1 rujukan yang sudah diperiksa ulama",
  },
  general_context: "Wudhu adalah bersuci dengan air pada anggota tubuh tertentu.",
  standalone_question: "Apa fardhu wudhu menurut madzhab Syafi'i?",
  model_info: { answer_model: "gemini-2.5-flash", prompt_version: "answer-v3", cached: false },
  citations: [
    {
      ...LEGACY_GROUNDED_RESPONSE.citations[0],
      review_level: "scholar_reviewed",
      source_type: "classical_book",
    },
  ],
};

const FOLLOW_UP_RESPONSE: AskQuestionResponse = {
  ...NEW_GROUNDED_RESPONSE,
  question: "Kalau lupa niat bagaimana?",
  answer_indonesian: "Wudhu tanpa niat tidak sah menurut madzhab Syafi'i.",
  answer_arabic: null,
  claims: [],
  evidence_label: {
    level: "kitab_cek_otomatis",
    text: "Dari kitab, dicek otomatis, belum diperiksa ulama",
  },
  standalone_question: "Bagaimana hukum wudhu jika lupa niat menurut madzhab Syafi'i?",
  citations: [
    {
      ...LEGACY_GROUNDED_RESPONSE.citations[0],
      passage_id: "passage-qa-7",
      book_title_latin: "Tanya Jawab Komunitas",
      review_level: "auto_checked",
      source_type: "community_qa",
      living_reference_path: "/references/passage-qa-7",
    },
  ],
};

const GENERAL_EXPLANATION_RESPONSE: AskQuestionResponse = {
  ...LEGACY_GROUNDED_RESPONSE,
  question: "Apa itu wudhu?",
  status: "abstained",
  confidence_level: "none",
  answer_mode: "general_explanation",
  question_type: "general_concept",
  evidence_label: {
    level: "penjelasan_umum",
    text: "Penjelasan umum dari AI — bukan kutipan kitab, bukan fatwa",
  },
  answer_indonesian: "Wudhu adalah cara bersuci sebelum shalat dengan membasuh anggota tubuh tertentu.",
  answer_arabic: null,
  claims: [],
  citations: [],
  general_context: null,
};

const HIGH_STAKES_IKHTILAF_RESPONSE: AskQuestionResponse = {
  question: "Bagaimana hukum talak tiga sekaligus menurut empat mazhab?",
  detected_language: "id",
  madhhab_filter: null,
  include_all_madhhabs: true,
  status: "answered",
  confidence_level: "medium",
  answer_indonesian: "Terdapat pembahasan lintas mazhab mengenai talak.",
  answer_arabic: null,
  claims: [],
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
      source_type: "bahtsul_masail",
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
  disclaimer: "Ky.ai bukan mufti.",
  abstention_reason: null,
  stage_timings_ms: {},
  question_type: "high_stakes",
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
  disclaimer: "Ky.ai bukan mufti.",
  abstention_reason:
    "Belum ditemukan rujukan terverifikasi yang cukup dalam korpus untuk menjawab pertanyaan ini secara akurat.",
  stage_timings_ms: { retrieval_ms: 5.0, total_ms: 5.2 },
};

// --- Helpers --------------------------------------------------------------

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

function bodyOf(spy: ReturnType<typeof mockFetchSequence>, call: number) {
  return JSON.parse(String(spy.mock.calls[call][1]?.body));
}

function typeAndSend(text: string) {
  const input = screen.getByLabelText("Pertanyaan Anda");
  fireEvent.change(input, { target: { value: text } });
  fireEvent.click(screen.getByRole("button", { name: "Tanya" }));
}

beforeEach(() => {
  window.sessionStorage.clear();
});

afterEach(() => {
  vi.restoreAllMocks();
});

// --- Tests ----------------------------------------------------------------

describe("Tanya Ky.ai chat", () => {
  it("renders the page with Indonesian labels and example chips; first question sends Syafi'i default without history", async () => {
    const fetchSpy = mockFetchSequence([{ payload: LEGACY_GROUNDED_RESPONSE }]);
    render(await AskPage({}));

    expect(screen.getByRole("heading", { name: "Tanya Ky.ai" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Bagaimana Ky.ai bekerja/i })).toHaveAttribute(
      "href",
      "/tentang",
    );
    const compareToggle = screen.getByRole("switch", { name: "Bandingkan 4 madzhab" });
    expect(compareToggle).not.toBeChecked();

    fireEvent.click(screen.getByRole("button", { name: "Apa saja yang membatalkan wudhu?" }));

    await waitFor(() => expect(screen.getByTestId("answer-turn-1")).toBeInTheDocument());
    expect(bodyOf(fetchSpy, 0)).toEqual({
      question: "Apa saja yang membatalkan wudhu?",
      madhhab: "shafii",
      include_all_madhhabs: false,
      language_preference: "auto",
    });
    expect(screen.getByTestId("user-message")).toHaveTextContent("Apa saja yang membatalkan wudhu?");
  });

  it("sends conversation history on follow-up questions and shows the new evidence badges", async () => {
    const fetchSpy = mockFetchSequence([
      { payload: NEW_GROUNDED_RESPONSE },
      { payload: FOLLOW_UP_RESPONSE },
    ]);
    render(<AskPanel />);

    typeAndSend("Apa fardhu wudhu menurut mazhab Syafi'i?");
    await waitFor(() => expect(screen.getByTestId("answer-turn-1")).toBeInTheDocument());

    // Enter sends; Shift+Enter does not.
    const input = screen.getByLabelText("Pertanyaan Anda");
    fireEvent.change(input, { target: { value: "Kalau lupa niat bagaimana?" } });
    fireEvent.keyDown(input, { key: "Enter", shiftKey: true });
    expect(fetchSpy).toHaveBeenCalledTimes(1);
    fireEvent.keyDown(input, { key: "Enter" });

    await waitFor(() => expect(screen.getByTestId("answer-turn-2")).toBeInTheDocument());
    expect(bodyOf(fetchSpy, 1)).toEqual({
      question: "Kalau lupa niat bagaimana?",
      madhhab: "shafii",
      include_all_madhhabs: false,
      language_preference: "auto",
      history: [
        { role: "user", content: "Apa fardhu wudhu menurut mazhab Syafi'i?" },
        { role: "assistant", content: NEW_GROUNDED_RESPONSE.answer_indonesian },
      ],
    });

    const turn1 = screen.getByTestId("answer-turn-1");
    const badge1 = within(turn1).getByTestId("answer-status-badge");
    expect(badge1).toHaveAttribute("data-evidence-level", "kitab_diperiksa_ulama");
    expect(badge1).toHaveTextContent("🟢");
    expect(badge1).toHaveTextContent("sudah diperiksa ulama");
    expect(within(turn1).getByTestId("citation-review-passage-shafii-101")).toHaveTextContent(
      "Diperiksa ulama",
    );
    expect(within(turn1).getByTestId("citation-source-type-passage-shafii-101")).toHaveTextContent(
      "Kitab",
    );
    expect(within(turn1).getByText("Juz 1, hal. 14, Kitab al-Taharah")).toBeInTheDocument();
    expect(within(turn1).getByTestId("general-context")).toHaveTextContent(
      "Penjelasan umum (bukan hukum)",
    );

    // Detail panel shows model info and the standalone question.
    const details = within(turn1).getByTestId("answer-details");
    expect(details).toHaveTextContent("gemini-2.5-flash");
    expect(details).toHaveTextContent("answer-v3");
    expect(details).toHaveTextContent("Apa fardhu wudhu menurut madzhab Syafi'i?");

    const turn2 = screen.getByTestId("answer-turn-2");
    const badge2 = within(turn2).getByTestId("answer-status-badge");
    expect(badge2).toHaveTextContent("🟡");
    expect(badge2).toHaveTextContent("dicek otomatis, belum diperiksa ulama");
    expect(within(turn2).getByTestId("citation-source-type-passage-qa-7")).toHaveTextContent(
      "Tanya-jawab komunitas (bukan fatwa resmi)",
    );
    expect(within(turn2).getByTestId("citation-review-passage-qa-7")).toHaveTextContent(
      "Dicek otomatis",
    );

    // Persisted to sessionStorage only.
    const stored = JSON.parse(window.sessionStorage.getItem(CHAT_STORAGE_KEY) ?? "[]");
    expect(stored).toHaveLength(4);

    // "Percakapan baru" clears the conversation.
    fireEvent.click(screen.getByRole("button", { name: "Percakapan baru" }));
    expect(screen.queryByTestId("answer-turn-1")).not.toBeInTheDocument();
    expect(window.sessionStorage.getItem(CHAT_STORAGE_KEY)).toBeNull();
  });

  it("limits history to the last 10 turns and truncates each to 2000 characters", () => {
    const turns = Array.from({ length: 14 }, (_, i) => ({
      role: (i % 2 === 0 ? "user" : "assistant") as "user" | "assistant",
      content: `${i}:` + "x".repeat(2500),
    }));
    const payload = buildHistoryPayload(turns);
    expect(payload).toHaveLength(MAX_HISTORY_TURNS);
    expect(payload[0].content.startsWith("4:")).toBe(true);
    expect(payload.every((t) => t.content.length <= MAX_HISTORY_TURN_CHARS)).toBe(true);
  });

  it("visually distinguishes a general explanation so it cannot be mistaken for a kitab answer", () => {
    render(<AnswerCard response={GENERAL_EXPLANATION_RESPONSE} turnNumber={1} />);

    const card = screen.getByTestId("answer-turn-1");
    expect(card).toHaveAttribute("data-answer-mode", "general_explanation");
    expect(card.className).toMatch(/border-dashed/);
    expect(screen.getByTestId("answer-status-badge")).toHaveTextContent("🔵");
    expect(screen.getByTestId("general-explanation-notice")).toHaveTextContent(
      /Bukan kutipan kitab dan bukan fatwa/,
    );
    expect(screen.getByText(/Wudhu adalah cara bersuci/)).toBeInTheDocument();
    expect(screen.queryByTestId("abstention-body")).not.toBeInTheDocument();
    expect(screen.queryByText(/Rujukan Kitab/)).not.toBeInTheDocument();
  });

  it("shows the high-stakes escalation banner and groups ikhtilaf citations per madhhab", async () => {
    const fetchSpy = mockFetchSequence([{ payload: HIGH_STAKES_IKHTILAF_RESPONSE }]);
    render(<AskPanel />);

    fireEvent.click(screen.getByRole("switch", { name: "Bandingkan 4 madzhab" }));
    typeAndSend("Bagaimana hukum talak tiga sekaligus menurut empat mazhab?");

    await waitFor(() => expect(screen.getByTestId("answer-turn-1")).toBeInTheDocument());
    expect(bodyOf(fetchSpy, 0)).toMatchObject({ madhhab: "all", include_all_madhhabs: true });

    const banner = screen.getByTestId("scholar-escalation-banner");
    expect(banner).toHaveTextContent(
      "Untuk kasus Anda, silakan bertanya langsung kepada kyai/ustadz setempat",
    );
    expect(banner).toHaveTextContent(/konsultasi langsung dengan ulama/);
    expect(screen.getByTestId("madhhab-group-shafii")).toHaveTextContent("Madzhab Syafi'i");
    expect(screen.getByTestId("madhhab-group-hanafi")).toHaveTextContent("Madzhab Hanafi");
    expect(screen.getByTestId("ikhtilaf-notice")).toHaveTextContent(/Syafi'i, Hanafi/);
    expect(screen.getByTestId("citation-source-type-passage-shafii-201")).toHaveTextContent(
      "Keputusan Bahtsul Masail",
    );
  });

  it("renders the honest abstention state", async () => {
    mockFetchSequence([{ payload: ABSTAINED_RESPONSE }]);
    render(<AskPanel />);
    typeAndSend("Pertanyaan tanpa sumber terverifikasi");

    await waitFor(() => expect(screen.getByTestId("abstention-body")).toBeInTheDocument());
    const badge = screen.getByTestId("answer-status-badge");
    expect(badge).toHaveAttribute("data-evidence-level", "tidak_ada_rujukan");
    expect(badge).toHaveTextContent("Belum ditemukan rujukan yang cukup");
    expect(screen.getByText(/Belum ditemukan rujukan terverifikasi yang cukup/)).toBeInTheDocument();
  });

  it("stays backward compatible: legacy response renders citations, Arabic RTL ≥22px and a conservative badge", async () => {
    mockFetchSequence([{ payload: LEGACY_GROUNDED_RESPONSE }]);
    render(<AskPanel />);
    typeAndSend("ما هي فروض الوضوء؟");

    await waitFor(() => expect(screen.getByTestId("answer-turn-1")).toBeInTheDocument());

    // User's Arabic question is rendered RTL.
    const userMsg = screen.getByTestId("user-message");
    expect(userMsg).toHaveAttribute("dir", "rtl");
    expect(userMsg).toHaveAttribute("lang", "ar");

    // No evidence_label from API: never claims scholar review.
    const badge = screen.getByTestId("answer-status-badge");
    expect(badge).toHaveAttribute("data-evidence-level", "kitab_cek_otomatis");
    expect(badge).toHaveTextContent("Jawaban dari kitab (1 rujukan)");
    expect(badge).not.toHaveTextContent("sudah diperiksa ulama");
    expect(screen.queryByTestId("general-explanation-notice")).not.toBeInTheDocument();
    expect(screen.getByTestId("answer-details")).toHaveTextContent("Belum tersedia dari server");

    const answerArabic = screen.getByTestId("answer-arabic");
    expect(answerArabic).toHaveAttribute("dir", "rtl");
    expect(answerArabic).toHaveClass("arabic-text");

    const card = screen.getByTestId("citation-card-passage-shafii-101");
    expect(within(card).queryByTestId("citation-expanded-passage-shafii-101")).not.toBeInTheDocument();
    fireEvent.click(within(card).getByRole("button", { name: "Lihat teks Arab asli" }));

    const arabicEl = within(card).getByTestId("citation-arabic-passage-shafii-101");
    expect(arabicEl).toHaveAttribute("dir", "rtl");
    expect(arabicEl).toHaveAttribute("lang", "ar");
    expect(arabicEl).toHaveClass("font-arabic", "arabic-text");
    expect(within(card).getByText("Fardhu wudhu ada enam perkara: niat dan membasuh wajah.")).toBeInTheDocument();
    expect(within(card).getByRole("link", { name: /Lihat halaman kitab/ })).toHaveAttribute(
      "href",
      "/references/passage-shafii-101",
    );
    // No review badge or source-type label invented when the API omits them.
    expect(within(card).queryByTestId("citation-review-passage-shafii-101")).not.toBeInTheDocument();
    expect(within(card).queryByTestId("citation-source-type-passage-shafii-101")).not.toBeInTheDocument();
  });

  it("shows an error with 'Coba lagi' that retries without duplicating the question", async () => {
    const fetchSpy = mockFetchSequence([
      { payload: { detail: "Layanan sedang sibuk" }, ok: false, status: 503 },
      { payload: LEGACY_GROUNDED_RESPONSE },
    ]);
    render(<AskPanel />);
    typeAndSend("Apa hukum wudhu?");

    await waitFor(() => expect(screen.getByRole("alert")).toBeInTheDocument());
    expect(screen.getByText("Maaf, jawaban belum bisa ditampilkan.")).toBeInTheDocument();
    expect(screen.getByText("Layanan sedang sibuk")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Coba lagi" }));
    await waitFor(() => expect(screen.getByTestId("answer-turn-1")).toBeInTheDocument());
    expect(screen.getAllByTestId("user-message")).toHaveLength(1);
    expect(bodyOf(fetchSpy, 1)).not.toHaveProperty("history");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("report button opens an honest placeholder that stores nothing", () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    render(<AnswerCard response={NEW_GROUNDED_RESPONSE} turnNumber={1} />);
    fireEvent.click(screen.getByRole("button", { name: /Laporkan kesalahan/ }));
    expect(screen.getByTestId("report-form")).toHaveTextContent("Fitur laporan segera hadir");
    expect(screen.queryByRole("button", { name: /Kirim/ })).not.toBeInTheDocument();
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("auto-sends a question passed from the home page", async () => {
    const fetchSpy = mockFetchSequence([{ payload: LEGACY_GROUNDED_RESPONSE }]);
    render(<AskPanel initialQuestion="Apa saja rukun shalat?" />);
    await waitFor(() => expect(screen.getByTestId("answer-turn-1")).toBeInTheDocument());
    expect(fetchSpy).toHaveBeenCalledTimes(1);
    expect(bodyOf(fetchSpy, 0).question).toBe("Apa saja rukun shalat?");
  });
});
