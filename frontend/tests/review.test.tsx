import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import AdminReviewPage from "@/app/admin/review/page";
import type { AuditEventListResponse, StagingRecord } from "@/lib/adminReview";
import type { CurrentActor, ReviewerDirectoryEntry } from "@/lib/auth";

const CURATOR_ID = "reviewer:11111111-1111-1111-1111-111111111111";
const SCHOLAR_ID = "reviewer:22222222-2222-2222-2222-222222222222";
const OTHER_CURATOR_ID = "reviewer:33333333-3333-3333-3333-333333333333";

const DIRECTORY: ReviewerDirectoryEntry[] = [
  { id: "11111111-1111-1111-1111-111111111111", actor_id: CURATOR_ID, display_name: "Ahmad", honorific: "Ust.", institution: "PP Lirboyo", role: "curator", is_active: true },
  { id: "22222222-2222-2222-2222-222222222222", actor_id: SCHOLAR_ID, display_name: "Fulan", honorific: "KH.", institution: "PP Tebuireng", role: "scholar_reviewer", is_active: true },
  { id: "33333333-3333-3333-3333-333333333333", actor_id: OTHER_CURATOR_ID, display_name: "Hasan", honorific: "Ust.", institution: null, role: "curator", is_active: true },
];

function actor(actorId: string, role: "curator" | "scholar_reviewer" | "admin", name: string, honorific: string): CurrentActor {
  return {
    actor_id: actorId,
    actor_type: "reviewer_session",
    display_name: name,
    roles: [role],
    can_verify_scholarly_attribution: role === "scholar_reviewer",
    reviewer: {
      id: actorId.replace("reviewer:", ""),
      email: `${name.toLowerCase()}@example.test`,
      display_name: name,
      honorific,
      institution: null,
      expertise: null,
      role,
      is_active: true,
      last_login_at: null,
    },
  };
}

const CURATOR = actor(CURATOR_ID, "curator", "Ahmad", "Ust.");
const SCHOLAR = actor(SCHOLAR_ID, "scholar_reviewer", "Fulan", "KH.");

const BASE_RECORD: StagingRecord = {
  id: "rec-001",
  provider: "synthetic_demo",
  source_type: "classical_book",
  staging_status: "pending",
  source_metadata_verified: false,
  text_transcription_verified: false,
  translation_verified: false,
  scholarly_attribution_verified: false,
  source_metadata_verified_by: null,
  text_transcription_verified_by: null,
  translation_verified_by: null,
  scholarly_attribution_verified_by: null,
  approved_by: null,
  license_status: "pending",
  license_evidence: null,
  metadata_only: false,
  original_arabic_text: "نص عربي أصلي غير قابل للتعديل في منصة المراجعة",
  normalized_search_text: "نص عربي اصلي غير قابل للتعديل في منصة المراجعة",
  footnotes_text: null,
  indonesian_translation: "Draf terjemahan sintetis untuk ditinjau.",
  book_title_arabic: "كتاب تجريبي للمراجعة",
  book_title_latin: "Fathul Mu'in",
  author_name: "Zainuddin al-Malibari",
  edition_identifier: "ed-2026",
  publisher: "Synthetic Press",
  publication_year: 2026,
  volume_number: 1,
  printed_page_label: "32",
  page_numbers_json: [32],
  document_storage_uri: null,
  document_mime_type: null,
  document_checksum_sha256: null,
  locator_type: "printed_page",
  locator_value: "32",
  madhhab: "shafii",
  external_source_url: "https://shamela.ws/book/123/32",
  external_reference_id: "ext-001",
  mcp_tool_name: null,
  retrieved_at: "2026-12-22T10:00:00Z",
  content_hash: "hash-001",
  dedup_key: "dedup-001",
  validation_errors_json: null,
  last_error: null,
  correction_notes: null,
  retry_count: 0,
  imported_passage_id: null,
  imported_at: null,
  created_at: "2026-12-22T10:00:00Z",
  updated_at: "2026-12-22T10:00:00Z",
};

const AUDIT_RESPONSE: AuditEventListResponse = {
  items: [
    {
      id: "aud-1",
      event_type: "ingestion.shamela_staged",
      actor_type: "reviewer_session",
      actor_id: CURATOR_ID,
      resource_type: "ingestion_staging_record",
      resource_id: "rec-001",
      request_id: "req-1",
      payload: { provider: "synthetic_demo" },
      created_at: "2026-12-22T10:00:01Z",
    },
    {
      id: "aud-2",
      event_type: "ingestion.staging_correction_requested",
      actor_type: "reviewer_session",
      actor_id: SCHOLAR_ID,
      resource_type: "ingestion_staging_record",
      resource_id: "rec-001",
      request_id: "req-2",
      payload: { decision: "correction_requested", notes: "Cocokkan nomor halaman dengan cetakan." },
      created_at: "2026-12-22T10:05:00Z",
    },
    {
      id: "aud-3",
      event_type: "ingestion.validation_updated",
      actor_type: "reviewer_session",
      actor_id: CURATOR_ID,
      resource_type: "ingestion_staging_record",
      resource_id: "rec-001",
      request_id: "req-3",
      payload: {
        updated_fields: ["indonesian_translation", "translation_verified"],
        gates: { translation_verified: { verified: true, by: CURATOR_ID } },
        invalidated_gates: ["scholarly_attribution_verified"],
      },
      created_at: "2026-12-22T10:06:00Z",
    },
  ],
};

function json(payload: unknown, status = 200): Response {
  return { ok: status >= 200 && status < 300, status, json: async () => payload } as Response;
}

type Handler = (url: string, method: string, body: Record<string, unknown> | null) => Response | undefined;

function mockBackend(me: CurrentActor, record: StagingRecord, extra: Handler = () => undefined) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    const method = (init?.method ?? "GET").toUpperCase();
    const body = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : null;
    const custom = extra(url, method, body);
    if (custom) return custom;
    if (url.endsWith("/api/v1/auth/me")) return json(me);
    if (url.endsWith("/api/v1/admin/reviewers/directory")) return json({ items: DIRECTORY });
    if (url.includes("/audit")) return json(AUDIT_RESPONSE);
    if (url.includes("/api/v1/admin/ingestion/staging?")) {
      return json({ items: [record], total: 1, limit: 50, offset: 0 });
    }
    return json({ error: { code: "not_found", message: "Not found" } }, 404);
  });
}

function signIn() {
  window.sessionStorage.setItem(
    "kyai.admin.session",
    JSON.stringify({ auth: { mode: "bearer", token: "session-token" }, expiresAt: null }),
  );
}

async function openFirstRecord() {
  render(<AdminReviewPage />);
  await waitFor(() => expect(screen.getByTestId("review-queue-list")).toBeInTheDocument());
  fireEvent.click(screen.getByTestId("queue-item-rec-001"));
  await waitFor(() => expect(screen.getByTestId("review-detail-panel")).toBeInTheDocument());
}

beforeEach(() => {
  window.sessionStorage.clear();
});

afterEach(() => {
  vi.restoreAllMocks();
  window.sessionStorage.clear();
});

describe("Periksa Kutipan (reviewer wizard)", () => {
  it("shows the plain-language queue with simple filters and no token UI", async () => {
    signIn();
    const fetchSpy = mockBackend(CURATOR, BASE_RECORD);
    render(<AdminReviewPage />);

    expect(await screen.findByText("Daftar yang perlu diperiksa")).toBeInTheDocument();
    for (const label of ["Belum diperiksa", "Perlu perbaikan", "Disetujui", "Ditolak"]) {
      expect(screen.getByRole("button", { name: label })).toBeInTheDocument();
    }
    expect(screen.queryByText(/Bearer/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/API Key/i)).not.toBeInTheDocument();
    expect(screen.getByText("Cari di Maktabah Syamilah")).toBeInTheDocument();
    expect(screen.getByLabelText("Simpan untuk diperiksa")).toBeChecked();

    await waitFor(() => expect(screen.getByTestId("review-queue-list")).toBeInTheDocument());
    const listCall = fetchSpy.mock.calls.find(([u]) => String(u).includes("/staging?"));
    expect(String(listCall?.[0])).toContain("staging_status=pending");
    const headers = listCall?.[1]?.headers as Record<string, string>;
    expect(headers.Authorization).toBe("Bearer session-token");

    fireEvent.click(screen.getByRole("button", { name: "Perlu perbaikan" }));
    await waitFor(() =>
      expect(
        fetchSpy.mock.calls.some(([u]) => String(u).includes("staging_status=correction_requested")),
      ).toBe(true),
    );
  });

  it("walks a curator through yes/no steps and hides the scholarly step", async () => {
    signIn();
    const afterText: StagingRecord = {
      ...BASE_RECORD,
      text_transcription_verified: true,
      text_transcription_verified_by: CURATOR_ID,
    };
    const fetchSpy = mockBackend(CURATOR, BASE_RECORD, (url, method) =>
      method === "PATCH" && url.endsWith("/validation") ? json(afterText) : undefined,
    );
    await openFirstRecord();

    expect(screen.getByTestId("wizard-progress")).toHaveTextContent("Langkah 1 dari 5");
    expect(
      screen.getByText("Apakah teks Arab ini SAMA PERSIS dengan kitab aslinya?"),
    ).toBeInTheDocument();
    const arabic = screen.getByTestId("detail-arabic-text");
    expect(arabic).toHaveAttribute("dir", "rtl");
    expect(arabic).toHaveAttribute("lang", "ar");
    expect(arabic).toHaveClass("font-arabic");
    expect(screen.getByTestId("open-shamela-link")).toHaveAttribute("href", BASE_RECORD.external_source_url);

    fireEvent.click(screen.getByRole("button", { name: /Ya, sama/ }));
    await waitFor(() => expect(screen.getByTestId("step-metadata")).toBeInTheDocument());
    const patchCall = fetchSpy.mock.calls.find(([, init]) => init?.method === "PATCH");
    const patchBody = JSON.parse(String(patchCall?.[1]?.body));
    expect(patchBody).toEqual({ text_transcription_verified: true });
    expect(patchBody).not.toHaveProperty("original_arabic_text");

    // Curator cannot tick the scholarly gate.
    fireEvent.click(screen.getByRole("button", { name: "4. Isi hukum" }));
    expect(screen.getByTestId("scholar-only-notice")).toHaveTextContent(
      "Langkah ini dikerjakan reviewer ilmiah (kyai/ustadz)",
    );
    expect(within(screen.getByTestId("step-scholar")).queryByRole("button", { name: /Ya, sudah benar/ })).toBeNull();

    // Final step explains the two-person rule for the text checker.
    fireEvent.click(screen.getByRole("button", { name: "Keputusan" }));
    expect(screen.getByText(/✔ Teks Arab diperiksa oleh Anda \(Ust\. Ahmad\)/)).toBeInTheDocument();
    expect(screen.getByTestId("approve-blockers")).toHaveTextContent("Aturan dua orang");
    expect(screen.getByRole("button", { name: "Setujui untuk diterbitkan" })).toBeDisabled();
  });

  it("lets a scholar tick the scholarly gate and shows who did each check", async () => {
    signIn();
    const ready: StagingRecord = {
      ...BASE_RECORD,
      text_transcription_verified: true,
      text_transcription_verified_by: CURATOR_ID,
      source_metadata_verified: true,
      source_metadata_verified_by: OTHER_CURATOR_ID,
      translation_verified: true,
      translation_verified_by: CURATOR_ID,
      license_status: "approved",
      license_evidence: "Pengarang wafat 987 H, domain publik.",
    };
    const fetchSpy = mockBackend(SCHOLAR, ready, (url, method) =>
      method === "PATCH" && url.endsWith("/validation")
        ? json({ ...ready, scholarly_attribution_verified: true, scholarly_attribution_verified_by: SCHOLAR_ID })
        : undefined,
    );
    await openFirstRecord();

    expect(screen.getByTestId("step-scholar")).toBeInTheDocument();
    expect(screen.getByText("Isi hukum & penisbatan sudah benar?")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Ya, sudah benar/ }));

    await waitFor(() => expect(screen.getByTestId("step-license")).toBeInTheDocument());
    const body = JSON.parse(
      String(fetchSpy.mock.calls.find(([, init]) => init?.method === "PATCH")?.[1]?.body),
    );
    expect(body).toEqual({ scholarly_attribution_verified: true });

    fireEvent.click(screen.getByRole("button", { name: "Keputusan" }));
    const summary = screen.getByTestId("check-summary");
    expect(summary).toHaveTextContent("✔ Teks Arab diperiksa oleh Ust. Ahmad");
    expect(summary).toHaveTextContent("✔ Judul, pengarang & halaman diperiksa oleh Ust. Hasan");
    expect(summary).toHaveTextContent("✔ Isi hukum & penisbatan diperiksa oleh Anda (KH. Fulan)");
  });

  it("shows the backend four-eyes 409 message verbatim", async () => {
    signIn();
    const message =
      "Aturan dua orang: Anda sudah memeriksa teks Arab item ini, jadi persetujuan penerbitan harus dilakukan reviewer lain.";
    const ready: StagingRecord = {
      ...BASE_RECORD,
      text_transcription_verified: true,
      text_transcription_verified_by: CURATOR_ID,
      source_metadata_verified: true,
      source_metadata_verified_by: CURATOR_ID,
      translation_verified: true,
      translation_verified_by: CURATOR_ID,
      scholarly_attribution_verified: true,
      scholarly_attribution_verified_by: SCHOLAR_ID,
      license_status: "approved",
      license_evidence: "Domain publik, pengarang wafat 987 H.",
    };
    mockBackend(SCHOLAR, ready, (url, method) =>
      method === "POST" && url.endsWith("/decision")
        ? json({ error: { code: "conflict", message, request_id: "r1" } }, 409)
        : undefined,
    );
    await openFirstRecord();

    expect(screen.getByTestId("step-final")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Setujui untuk diterbitkan" }));
    fireEvent.click(await screen.findByRole("button", { name: "Ya, setujui" }));
    await waitFor(() => expect(screen.getByTestId("wizard-error")).toHaveTextContent(message));
    expect(screen.getByTestId("wizard-error").textContent).toBe(message);
  });

  it("'Ada yang beda' opens a note box and sends Minta Perbaikan with the note", async () => {
    signIn();
    const fetchSpy = mockBackend(CURATOR, BASE_RECORD, (url, method) =>
      method === "POST" && url.endsWith("/decision")
        ? json({ ...BASE_RECORD, staging_status: "correction_requested", correction_notes: "x" })
        : undefined,
    );
    await openFirstRecord();

    fireEvent.click(screen.getByRole("button", { name: /Ada yang beda/ }));
    const sendButton = screen.getByRole("button", { name: "Minta Perbaikan" });
    expect(sendButton).toBeDisabled();
    fireEvent.change(screen.getByLabelText(/Apa yang beda/), {
      target: { value: "Di baris kedua ada kata yang kurang." },
    });
    fireEvent.click(sendButton);

    await waitFor(() =>
      expect(screen.getByTestId("detail-staging-status")).toHaveTextContent("Perlu perbaikan"),
    );
    const call = fetchSpy.mock.calls.find(([u]) => String(u).endsWith("/decision"));
    expect(JSON.parse(String(call?.[1]?.body))).toEqual({
      decision: "correction_requested",
      notes: "[Teks Arab] Di baris kedua ada kata yang kurang.",
    });
  });

  it("requires licence evidence before saving 'Boleh ditampilkan ke publik?'", async () => {
    signIn();
    const fetchSpy = mockBackend(CURATOR, BASE_RECORD, (url, method) =>
      method === "PATCH" ? json({ ...BASE_RECORD, license_status: "approved", license_evidence: "Pengarang wafat 987 H." }) : undefined,
    );
    await openFirstRecord();
    fireEvent.click(screen.getByRole("button", { name: "5. Izin tampil" }));
    expect(screen.getByText("Boleh ditampilkan ke publik?")).toBeInTheDocument();
    const save = screen.getByRole("button", { name: "Simpan keputusan izin" });
    expect(save).toBeDisabled();
    fireEvent.change(screen.getByLabelText(/Bukti atau alasan/), { target: { value: "Pengarang wafat 987 H." } });
    expect(save).toBeEnabled();
    fireEvent.click(save);
    await waitFor(() => expect(fetchSpy.mock.calls.some(([, i]) => i?.method === "PATCH")).toBe(true));
    const body = JSON.parse(String(fetchSpy.mock.calls.find(([, i]) => i?.method === "PATCH")?.[1]?.body));
    expect(body).toEqual({ license_status: "approved", license_evidence: "Pengarang wafat 987 H." });
  });

  it("approves, publishes and links to the living reference", async () => {
    signIn();
    const ready: StagingRecord = {
      ...BASE_RECORD,
      text_transcription_verified: true,
      text_transcription_verified_by: CURATOR_ID,
      source_metadata_verified: true,
      source_metadata_verified_by: CURATOR_ID,
      translation_verified: true,
      translation_verified_by: CURATOR_ID,
      scholarly_attribution_verified: true,
      scholarly_attribution_verified_by: SCHOLAR_ID,
      license_status: "approved",
      license_evidence: "Domain publik, pengarang wafat 987 H.",
    };
    mockBackend(SCHOLAR, ready, (url, method) => {
      if (method === "POST" && url.endsWith("/decision")) {
        return json({ ...ready, staging_status: "approved", approved_by: SCHOLAR_ID });
      }
      if (method === "POST" && url.endsWith("/import")) {
        return json({ staging_record_id: "rec-001", passage_id: "passage-99", source_id: "s", book_id: null, edition_id: null, volume_id: null, page_ids: [], document_id: null, metadata_only: false, audit_event_type: "ingestion.imported", details: {} });
      }
      return undefined;
    });
    await openFirstRecord();
    fireEvent.click(screen.getByRole("button", { name: "Setujui untuk diterbitkan" }));
    fireEvent.click(await screen.findByRole("button", { name: "Ya, setujui" }));
    await waitFor(() => expect(screen.getByTestId("detail-staging-status")).toHaveTextContent("Disetujui"));
    expect(screen.getByText(/Disetujui oleh Anda \(KH\. Fulan\)/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Terbitkan ke perpustakaan publik" }));
    await waitFor(() =>
      expect(screen.getByTestId("living-reference-link")).toHaveAttribute("href", "/references/passage-99"),
    );
  });

  it("shows Riwayat pemeriksaan as plain Indonesian sentences with reviewer names", async () => {
    signIn();
    mockBackend(CURATOR, BASE_RECORD);
    await openFirstRecord();

    await waitFor(() => expect(screen.getByTestId("audit-history-list")).toBeInTheDocument());
    const history = screen.getByTestId("audit-history-list");
    expect(screen.getByText("Riwayat pemeriksaan")).toBeInTheDocument();
    expect(history).toHaveTextContent(
      "Kutipan diambil dari Maktabah Syamilah dan disimpan untuk diperiksa.",
    );
    expect(history).toHaveTextContent("Diminta perbaikan.");
    expect(history).toHaveTextContent("oleh KH. Fulan");
    expect(history).toHaveTextContent("Catatan: Cocokkan nomor halaman dengan cetakan.");
    expect(history).toHaveTextContent("✔ Terjemahan sudah benar.");
    expect(history).toHaveTextContent("harus diperiksa ulang");
    expect(history).not.toHaveTextContent("ingestion.");
  });
});
