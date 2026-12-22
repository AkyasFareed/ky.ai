import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import AdminReviewPage from "@/app/admin/review/page";
import type {
  AuditEventListResponse,
  ImportResultResponse,
  StagingRecord,
  StagingRecordListResponse,
} from "@/lib/adminReview";

const BASE_RECORD: StagingRecord = {
  id: "rec-001",
  provider: "synthetic_demo",
  source_type: "classical_book",
  staging_status: "pending",
  source_metadata_verified: true,
  text_transcription_verified: false,
  translation_verified: false,
  scholarly_attribution_verified: false,
  license_status: "pending",
  license_evidence: null,
  metadata_only: false,
  original_arabic_text: "نص عربي أصلي غير قابل للتعديل في منصة المراجعة",
  normalized_search_text: "نص عربي اصلي غير قابل للتعديل في منصة المراجعة",
  footnotes_text: null,
  indonesian_translation: "Draf terjemahan sintetis untuk ditinjau.",
  book_title_arabic: "كتاب تجريبي للمراجعة",
  book_title_latin: "Synthetic Review Book",
  author_name: "Synthetic Author",
  edition_identifier: "ed-2026",
  publisher: "Synthetic Press",
  publication_year: 2026,
  volume_number: 1,
  printed_page_label: "42",
  page_numbers_json: [42],
  document_storage_uri: null,
  document_mime_type: null,
  document_checksum_sha256: null,
  locator_type: "printed_page",
  locator_value: "42",
  madhhab: "shafii",
  external_source_url: null,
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
      event_type: "ingestion.staged",
      actor_type: "admin",
      actor_id: "curator-1",
      resource_type: "ingestion_staging_record",
      resource_id: "rec-001",
      request_id: "req-1",
      payload: { provider: "synthetic_demo" },
      created_at: "2026-12-22T10:00:01Z",
    },
    {
      id: "aud-2",
      event_type: "ingestion.decision_recorded",
      actor_type: "admin",
      actor_id: "reviewer-1",
      resource_type: "ingestion_staging_record",
      resource_id: "rec-001",
      request_id: "req-2",
      payload: { decision: "correction_requested", notes: "Verify page number against scan." },
      created_at: "2026-12-22T10:05:00Z",
    },
  ],
};

function makeJsonResponse(payload: unknown, ok = true, status = 200): Response {
  return {
    ok,
    status,
    json: async () => payload,
  } as Response;
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("Sprint 6 & 8 Reviewer Dashboard", () => {
  it("supports Bearer JWT authentication mode sending Authorization: Bearer header without leaking secrets", async () => {
    const listResponse: StagingRecordListResponse = {
      items: [BASE_RECORD],
      total: 1,
      limit: 50,
      offset: 0,
    };

    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/audit")) {
        return makeJsonResponse(AUDIT_RESPONSE);
      }
      return makeJsonResponse(listResponse);
    });

    render(<AdminReviewPage />);

    const modeSelect = screen.getByLabelText("Authentication Mode") as HTMLSelectElement;
    expect(modeSelect.value).toBe("bearer");

    const tokenInput = screen.getByLabelText("Bearer JWT Token");
    expect(tokenInput).toHaveAttribute("type", "password");
    fireEvent.change(tokenInput, { target: { value: "eyJhbGciOiJIUzI1NiJ9.test.sig" } });
    fireEvent.click(screen.getByRole("button", { name: "Unlock Reviewer Queue" }));

    await waitFor(() => {
      expect(screen.getByTestId("review-queue-list")).toBeInTheDocument();
    });

    const [, init] = fetchSpy.mock.calls[0];
    const headers = init?.headers as Record<string, string>;
    expect(headers["Authorization"]).toBe("Bearer eyJhbGciOiJIUzI1NiJ9.test.sig");
    expect(headers["X-Admin-API-Key"]).toBeUndefined();
    // Ensure token is not rendered in DOM after unlock
    expect(screen.queryByText(/eyJhbGciOiJIUzI1NiJ9/)).not.toBeInTheDocument();
  });

  it("gates access behind Admin API Key dev fallback and sends X-Admin-API-Key header on unlock", async () => {
    const listResponse: StagingRecordListResponse = {
      items: [BASE_RECORD],
      total: 1,
      limit: 50,
      offset: 0,
    };

    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/audit")) {
        return makeJsonResponse(AUDIT_RESPONSE);
      }
      return makeJsonResponse(listResponse);
    });

    render(<AdminReviewPage />);

    // Queue is hidden behind session gate initially
    expect(screen.getByTestId("admin-key-gate")).toBeInTheDocument();
    expect(screen.queryByTestId("review-queue-list")).not.toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Authentication Mode"), {
      target: { value: "api_key" },
    });
    const keyInput = screen.getByLabelText("Admin API Key");
    expect(keyInput).toHaveAttribute("type", "password");
    fireEvent.change(keyInput, { target: { value: "session-secret-key" } });
    fireEvent.click(screen.getByRole("button", { name: "Unlock Reviewer Queue" }));

    await waitFor(() => {
      expect(screen.getByTestId("review-queue-list")).toBeInTheDocument();
    });

    // Verify X-Admin-API-Key header was sent
    const [, init] = fetchSpy.mock.calls[0];
    expect((init?.headers as Record<string, string>)["X-Admin-API-Key"]).toBe("session-secret-key");

    // Verify immutable Arabic text display (read-only <p>, NOT an input/textarea)
    const arabicEl = screen.getByTestId("immutable-arabic-text");
    expect(arabicEl.tagName).toBe("P");
    expect(arabicEl).toHaveAttribute("dir", "rtl");
    expect(arabicEl).toHaveAttribute("lang", "ar");
    expect(arabicEl).toHaveClass("font-arabic");
    expect(screen.getByTestId("immutable-arabic-badge")).toHaveTextContent(/Immutable/i);

    // Verify Audit History rendered
    await waitFor(() => {
      expect(screen.getByTestId("audit-history-list")).toBeInTheDocument();
    });
    expect(screen.getByText("ingestion.staged")).toBeInTheDocument();
    expect(screen.getByText("ingestion.decision_recorded")).toBeInTheDocument();
    expect(screen.getByText(/Verify page number against scan\./i)).toBeInTheDocument();
  });

  it("supports queue filtering, 5 independent verification toggles, Approve/Reject/Request Correction, and Controlled Import", async () => {
    let currentRecord: StagingRecord = { ...BASE_RECORD };

    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      const method = init?.method ?? "GET";

      if (url.includes("/audit")) {
        return makeJsonResponse(AUDIT_RESPONSE);
      }
      if (url.includes("/validation") && method === "PATCH") {
        const body = JSON.parse(String(init?.body));
        currentRecord = {
          ...currentRecord,
          ...body,
        };
        return makeJsonResponse(currentRecord);
      }
      if (url.includes("/decision") && method === "POST") {
        const body = JSON.parse(String(init?.body)) as {
          decision: StagingRecord["staging_status"];
          notes?: string;
        };
        currentRecord = {
          ...currentRecord,
          staging_status: body.decision,
          correction_notes: body.notes ?? currentRecord.correction_notes,
        };
        return makeJsonResponse(currentRecord);
      }
      if (url.includes("/import") && method === "POST") {
        const importRes: ImportResultResponse = {
          staging_record_id: currentRecord.id,
          source_id: "src-1",
          book_id: "book-1",
          edition_id: "ed-1",
          volume_id: "vol-1",
          page_ids: ["page-1"],
          document_id: null,
          passage_id: "passage-imported-99",
          metadata_only: false,
          audit_event_type: "ingestion.imported",
          details: {},
        };
        return makeJsonResponse(importRes);
      }
      return makeJsonResponse({
        items: [currentRecord],
        total: 1,
        limit: 50,
        offset: 0,
      } satisfies StagingRecordListResponse);
    });

    render(<AdminReviewPage />);

    // Unlock session via dev fallback Admin API Key
    fireEvent.change(screen.getByLabelText("Authentication Mode"), {
      target: { value: "api_key" },
    });
    fireEvent.change(screen.getByLabelText("Admin API Key"), { target: { value: "test-key" } });
    fireEvent.click(screen.getByRole("button", { name: "Unlock Reviewer Queue" }));

    await waitFor(() => {
      expect(screen.getByTestId("review-detail-panel")).toBeInTheDocument();
    });

    // Filter queue by staging_status = correction_requested
    fireEvent.change(screen.getByLabelText("Staging Status"), {
      target: { value: "correction_requested" },
    });
    await waitFor(() => {
      expect(
        fetchSpy.mock.calls.some(([u]) => String(u).includes("staging_status=correction_requested")),
      ).toBe(true);
    });

    // Toggle all 5 independent verification gates
    fireEvent.click(screen.getByLabelText("Arabic transcription verified"));
    fireEvent.click(screen.getByLabelText("Translation verified"));
    fireEvent.click(screen.getByLabelText("Scholarly attribution verified"));
    fireEvent.change(screen.getByLabelText("License Status (Gate 5)"), {
      target: { value: "approved" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save Validation & Metadata" }));

    await waitFor(() => {
      expect(screen.getByText("Validation gates and metadata saved.")).toBeInTheDocument();
    });

    const patchCall = fetchSpy.mock.calls.find(
      ([u, i]) => String(u).includes("/validation") && i?.method === "PATCH",
    );
    expect(patchCall).toBeDefined();
    const patchBody = JSON.parse(String(patchCall?.[1]?.body));
    expect(patchBody.source_metadata_verified).toBe(true);
    expect(patchBody.text_transcription_verified).toBe(true);
    expect(patchBody.translation_verified).toBe(true);
    expect(patchBody.scholarly_attribution_verified).toBe(true);
    expect(patchBody.license_status).toBe("approved");
    expect(patchBody).not.toHaveProperty("original_arabic_text");

    // Request Correction with notes
    fireEvent.change(screen.getByLabelText(/Reviewer Notes/i), {
      target: { value: "Check footnote citation." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Request Correction" }));
    await waitFor(() => {
      expect(screen.getByTestId("detail-staging-status")).toHaveTextContent(
        "correction requested",
      );
    });

    // Approve
    fireEvent.click(screen.getByRole("button", { name: "Approve" }));
    await waitFor(() => {
      expect(screen.getByTestId("detail-staging-status")).toHaveTextContent("approved");
    });

    // Controlled Import -> exposes direct link to Living Reference
    fireEvent.click(screen.getByRole("button", { name: "Import to Knowledge Base" }));
    await waitFor(() => {
      expect(
        screen.getByText(/Imported into public knowledge base \(Passage passage-imported-99\)/i),
      ).toBeInTheDocument();
    });

    const detailPanel = screen.getByTestId("review-detail-panel");
    const livingRefLink = within(detailPanel).getByRole("link", {
      name: /Open Living Reference/i,
    });
    expect(livingRefLink).toHaveAttribute("href", "/references/passage-imported-99");
  });
});
