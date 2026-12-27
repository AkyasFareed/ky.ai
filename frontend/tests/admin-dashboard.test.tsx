import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import AdminOwnerPage from "@/app/admin/page";
import type {
  AcquisitionBook,
  AcquisitionStatus,
  CoverageSubject,
  LlmUsageResponse,
} from "@/lib/adminOps";
import type { CurrentActor } from "@/lib/auth";

const ADMIN: CurrentActor = {
  actor_id: "reviewer:aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
  actor_type: "reviewer_session",
  display_name: "Pemilik",
  roles: ["admin"],
  can_verify_scholarly_attribution: false,
  reviewer: {
    id: "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
    email: "owner@example.test",
    display_name: "Pemilik",
    honorific: null,
    institution: null,
    expertise: null,
    role: "admin",
    is_active: true,
    last_login_at: null,
  },
};

const STATUS: AcquisitionStatus = {
  paused: false,
  paused_reason: null,
  paused_by: null,
  paused_at: null,
  license_policy: "manual",
  last_run_at: "2026-12-27T01:00:00Z",
  jobs: { queued: 4, running: 0, succeeded: 20, failed: 1, skipped: 2 },
  counts: {
    discovered_books: 120,
    acquired_books: 30,
    staged_passages: 900,
    auto_checked_passages: 400,
    scholar_reviewed_passages: 75,
    public_passages: 60,
    restricted_passages: 12,
    quarantined_passages: 3,
    embedded_passages: 60,
    books_awaiting_license: 2,
  },
  budgets: [{ connector: "shamela", kind: "mcp_calls", daily_limit: 500, used_today: 120 }],
};

const COVERAGE: CoverageSubject[] = [
  { key: "thaharah", label_id: "Thaharah", label_ar: "الطهارة", public_passages: 40, total_passages: 90, books: 5, status: "cukup", last_acquired_at: null },
  { key: "zakat", label_id: "Zakat", label_ar: null, public_passages: 0, total_passages: 0, books: 0, status: "kosong", last_acquired_at: null },
  { key: "shalat", label_id: "Shalat", label_ar: null, public_passages: 4, total_passages: 20, books: 2, status: "tipis", last_acquired_at: null },
];

const BOOK: AcquisitionBook = {
  id: "book-1",
  connector: "shamela",
  external_book_id: "123",
  title: "Fathul Mu'in",
  author_name: "Zainuddin al-Malibari",
  author_death_year_hijri: 987,
  license_status: "pending",
  license_evidence: null,
  passages_staged: 40,
  passages_public: 0,
};

const USAGE: LlmUsageResponse = {
  today: { requests: 42, input_tokens: 12000, output_tokens: 3400, estimated_cost_usd: null, cache_hits: 5, errors: 0 },
  last_7_days: [{ date: "2026-12-26", requests: 30, input_tokens: 9000, output_tokens: 2000, estimated_cost_usd: null }],
  models: { answer_model: "gemini-2.5-flash", embedding_model: "text-embedding-004" },
  daily_request_budget: null,
};

function json(payload: unknown, status = 200): Response {
  return { ok: status >= 200 && status < 300, status, json: async () => payload } as Response;
}

type Route = (url: string, method: string, body: Record<string, unknown> | null) => Response | undefined;

function mockBackend(extra: Route = () => undefined, opts: { acquisitionMissing?: boolean } = {}) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    const method = (init?.method ?? "GET").toUpperCase();
    const body = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : null;
    const custom = extra(url, method, body);
    if (custom) return custom;
    if (url.endsWith("/api/v1/auth/me")) return json(ADMIN);
    if (url.endsWith("/reviewers/directory")) return json({ items: [] });
    if (url.includes("/admin/acquisition/") && opts.acquisitionMissing) {
      return json({ error: { code: "not_found", message: "Not Found" } }, 404);
    }
    if (url.endsWith("/admin/acquisition/status")) return json(STATUS);
    if (url.endsWith("/admin/acquisition/coverage")) return json({ subjects: COVERAGE });
    if (url.includes("/admin/acquisition/books?")) return json({ items: [BOOK], total: 1 });
    if (url.includes("/admin/acquisition/quarantine")) {
      return json({ items: [{ staging_record_id: "rec-q", book_title: "Kitab X", page_label: "5", reasons: ["Teks Arab terpotong"], created_at: "2026-12-26T00:00:00Z" }], total: 1 });
    }
    if (url.includes("/admin/acquisition/jobs")) {
      return json({ items: [{ id: "job-1", job_type: "fetch_book", connector: "shamela", subject_key: "zakat", external_id: "9", status: "failed", attempts: 3, last_error: "Jatah harian habis", created_at: "2026-12-26T00:00:00Z", updated_at: "2026-12-26T01:00:00Z" }], total: 1 });
    }
    if (url.endsWith("/admin/llm/usage")) return json(USAGE);
    if (url.endsWith("/admin/llm/models")) {
      return json({ configured: { answer_model: "gemini-2.5-flash" }, available: { answer_model: true, embedding_model: false }, checked_at: null, error: null });
    }
    if (url.endsWith("/health")) return json({ status: "ok", service: "api", version: "1.0", environment: "test", default_madhhab: "shafii", supported_madhhabs: [], timestamp: "" });
    if (url.endsWith("/health/db")) return json({ status: "ok", database: "connected", dialect: "postgresql", pgvector_enabled: true, latency_ms: 2, timestamp: "" });
    return json({ error: { code: "not_found", message: "Not Found" } }, 404);
  });
}

beforeEach(() => {
  window.sessionStorage.setItem(
    "kyai.admin.session",
    JSON.stringify({ auth: { mode: "bearer", token: "owner-token" }, expiresAt: null }),
  );
});
afterEach(() => {
  vi.restoreAllMocks();
  window.sessionStorage.clear();
});

describe("Dasbor Pemilik", () => {
  it("renders big number tiles, coverage worst-first, quarantine and failed jobs", async () => {
    mockBackend();
    render(<AdminOwnerPage />);

    expect(await screen.findByTestId("tile-discovered_books")).toHaveTextContent("120");
    for (const label of ["Kitab ditemukan", "Kitab diambil", "Kutipan diproses", "Diperiksa ulama", "Dicek otomatis", "Tampil ke publik", "Dibatasi", "Karantina"]) {
      expect(within(screen.getByTestId("count-tiles")).getByText(label)).toBeInTheDocument();
    }
    await waitFor(() => expect(screen.getAllByTestId("coverage-row")).toHaveLength(3));
    const rows = screen.getAllByTestId("coverage-row");
    expect(rows[0]).toHaveTextContent("Zakat");
    expect(rows[0]).toHaveTextContent("Kosong");
    expect(rows[1]).toHaveTextContent("Shalat");
    expect(rows[2]).toHaveTextContent("Thaharah");

    expect(await screen.findByText("Teks Arab terpotong")).toBeInTheDocument();
    expect(await screen.findByText(/Penyebab: Jatah harian habis/)).toBeInTheDocument();
    expect(await screen.findByText(/Server Ky.ai: 🟢 Berjalan/)).toBeInTheDocument();
  });

  it("pauses automatic acquisition only after a reason and confirmation", async () => {
    const fetchSpy = mockBackend((url, method, body) =>
      method === "POST" && url.endsWith("/admin/acquisition/pause")
        ? json({ ...STATUS, paused: true, paused_reason: body?.reason, paused_by: ADMIN.actor_id, paused_at: "2026-12-27T02:00:00Z" })
        : undefined,
    );
    render(<AdminOwnerPage />);

    const toggle = await screen.findByRole("switch", { name: "Pengambilan otomatis" });
    expect(toggle).toHaveAttribute("aria-checked", "true");
    fireEvent.click(toggle);

    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent("Hentikan pengambilan otomatis?");
    const confirm = within(dialog).getByRole("button", { name: "Ya, hentikan" });
    expect(confirm).toBeDisabled();
    expect(fetchSpy.mock.calls.some(([u]) => String(u).endsWith("/pause"))).toBe(false);

    fireEvent.change(within(dialog).getByLabelText(/Alasan menghentikan/), {
      target: { value: "Ada kutipan janggal, cek dulu" },
    });
    fireEvent.click(confirm);

    await waitFor(() => expect(screen.getByTestId("acquisition-state")).toHaveTextContent("Sedang dihentikan"));
    expect(screen.getByText(/Alasan: Ada kutipan janggal, cek dulu/)).toBeInTheDocument();
    const pauseCall = fetchSpy.mock.calls.find(([u]) => String(u).endsWith("/pause"));
    expect(JSON.parse(String(pauseCall?.[1]?.body))).toEqual({ reason: "Ada kutipan janggal, cek dulu" });
    expect(screen.getByRole("switch", { name: "Pengambilan otomatis" })).toHaveAttribute("aria-checked", "false");
  });

  it("cancelling the pause dialog sends nothing", async () => {
    const fetchSpy = mockBackend();
    render(<AdminOwnerPage />);
    fireEvent.click(await screen.findByRole("switch", { name: "Pengambilan otomatis" }));
    fireEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Batal" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(fetchSpy.mock.calls.some(([u]) => String(u).endsWith("/pause"))).toBe(false);
  });

  it("shows 'Biaya: belum diatur' when the cost is null, and model availability", async () => {
    mockBackend();
    render(<AdminOwnerPage />);
    expect(await screen.findByTestId("llm-cost-today")).toHaveTextContent("Biaya: belum diatur");
    expect(screen.getByText(/Batas harian: belum diatur/)).toBeInTheDocument();
    await waitFor(() => expect(screen.getByText(/gemini-2.5-flash/).parentElement).toHaveTextContent("✔ Tersedia"));
    expect(screen.getByText(/text-embedding-004/).parentElement).toHaveTextContent("✖ Tidak tersedia");
  });

  it("degrades gracefully with 'belum aktif' when acquisition endpoints return 404", async () => {
    mockBackend(() => undefined, { acquisitionMissing: true });
    render(<AdminOwnerPage />);
    await waitFor(() =>
      expect(screen.getAllByText(/Fitur ini belum aktif di server/).length).toBeGreaterThanOrEqual(4),
    );
    expect(screen.queryByTestId("count-tiles")).not.toBeInTheDocument();
    // Independent cards still work.
    expect(await screen.findByTestId("llm-cost-today")).toBeInTheDocument();
  });

  it("requires evidence and explains the legal meaning before approving a book licence", async () => {
    const fetchSpy = mockBackend((url, method) =>
      method === "POST" && url.endsWith("/books/book-1/license") ? json({ ...BOOK, license_status: "approved" }) : undefined,
    );
    render(<AdminOwnerPage />);
    const book = await screen.findByTestId("license-book");
    fireEvent.click(within(book).getByRole("button", { name: "Setujui" }));
    expect(book).toHaveTextContent("Teks lengkap kitab ini boleh ditampilkan ke publik");
    const save = within(book).getByRole("button", { name: "Simpan keputusan: Setujui" });
    expect(save).toBeDisabled();
    fireEvent.change(within(book).getByLabelText(/Bukti atau alasan/), { target: { value: "pendek" } });
    expect(save).toBeDisabled();
    fireEvent.change(within(book).getByLabelText(/Bukti atau alasan/), {
      target: { value: "Pengarang wafat 987 H, domain publik." },
    });
    fireEvent.click(save);
    await waitFor(() => expect(screen.queryByTestId("license-book")).not.toBeInTheDocument());
    const call = fetchSpy.mock.calls.find(([u]) => String(u).endsWith("/license"));
    expect(JSON.parse(String(call?.[1]?.body))).toEqual({
      decision: "approved",
      evidence: "Pengarang wafat 987 H, domain publik.",
    });
  });

  it("runs acquisition now and reports the result", async () => {
    mockBackend((url, method) =>
      method === "POST" && url.endsWith("/admin/acquisition/run")
        ? json({ processed: 5, succeeded: 4, failed: 1, skipped: 0, stopped_reason: null, duration_ms: 900 })
        : undefined,
    );
    render(<AdminOwnerPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Jalankan sekarang" }));
    expect(await screen.findByTestId("acquisition-run-result")).toHaveTextContent("5 tugas diproses — 4 berhasil, 1 gagal");
  });
  it("keeps stats, metrics and embedding sync inside the collapsed 'Alat teknis' section", async () => {
    const fetchSpy = mockBackend((url, method) => {
      if (url.endsWith("/admin/stats")) {
        return json({ sources_total: 4, sources_public_eligible: 3, books_total: 6, passages_total: 25, passages_public_eligible: 20, embeddings_total: 18, staging_by_status: { pending: 1, processing: 0, correction_requested: 0, approved: 1, rejected: 0 }, audit_events_total: 9 });
      }
      if (url.endsWith("/admin/metrics")) {
        return json({ requests_total: 10, errors_4xx: 1, errors_5xx: 0, auth_failures: 0, rate_limited_total: 0, timeouts_total: 0, avg_latency_ms: 12, domains: {} });
      }
      if (method === "POST" && url.endsWith("/embeddings/sync")) {
        return json({ model_name: "m", model_version: "1", dimensions: 768, updated_count: 7, skipped_count: 0, failed_count: 0 });
      }
      return undefined;
    });
    render(<AdminOwnerPage />);
    expect(fetchSpy.mock.calls.some(([u]) => String(u).endsWith("/admin/stats"))).toBe(false);
    const summary = await screen.findByText("Alat teknis (untuk tim IT)");
    const details = summary.closest("details")!;
    details.open = true;
    fireEvent(details, new Event("toggle"));
    expect(await screen.findByText(/Kutipan: 25 \(publik 20\)/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Perbarui indeks makna (50 kutipan)" }));
    expect(await screen.findByText(/Selesai: 7 diperbarui/)).toBeInTheDocument();
  });
});
