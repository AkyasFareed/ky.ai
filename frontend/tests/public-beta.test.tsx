import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import AdminOpsPage from "@/app/admin/page";
import PrivacyPage from "@/app/privacy/page";
import TentangPage from "@/app/tentang/page";
import TermsPage from "@/app/terms/page";
import type {
  AdminMetricsResponse,
  AdminStatsResponse,
  EmbeddingSyncResponse,
} from "@/lib/adminOps";

const MOCK_STATS: AdminStatsResponse = {
  sources_total: 4,
  sources_public_eligible: 3,
  books_total: 6,
  passages_total: 25,
  passages_public_eligible: 20,
  embeddings_total: 18,
  staging_by_status: {
    pending: 3,
    processing: 0,
    correction_requested: 1,
    approved: 2,
    rejected: 1,
  },
  audit_events_total: 42,
};

const MOCK_METRICS: AdminMetricsResponse = {
  requests_total: 128,
  errors_4xx: 3,
  errors_5xx: 0,
  auth_failures: 1,
  rate_limited_total: 2,
  timeouts_total: 0,
  avg_latency_ms: 14.5,
  domains: {
    retrieval: { count: 40, avg_latency_ms: 11.2 },
    answers: { count: 15, avg_latency_ms: 210.4 },
    ingestion: { count: 10, avg_latency_ms: 8.6 },
    references: { count: 22, avg_latency_ms: 5.1 },
  },
};

const MOCK_SYNC_RESULT: EmbeddingSyncResponse = {
  model_name: "models/gemini-embedding-2",
  model_version: "2",
  dimensions: 1536,
  updated_count: 2,
  skipped_count: 18,
  failed_count: 0,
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

describe("Public Beta Admin Ops Dashboard & Legal Pages", () => {
  it("renders the Privacy Policy in Indonesian with sessionStorage and Gemini API disclosure", () => {
    render(<PrivacyPage />);

    expect(screen.getByRole("heading", { name: "Kebijakan Privasi" })).toBeInTheDocument();
    expect(screen.getAllByText(/Google Gemini API/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/sessionStorage/)).toBeInTheDocument();
    expect(screen.getByText(/catatan pemeriksaan internal yang\s+tidak dapat diubah/)).toBeInTheDocument();
  });

  it("renders Terms & Disclaimer in Indonesian with non-mufti and abstention policies", () => {
    render(<TermsPage />);

    expect(
      screen.getByRole("heading", { name: /Ketentuan Penggunaan & Penafian/i }),
    ).toBeInTheDocument();
    expect(screen.getByText("bukan mufti")).toBeInTheDocument();
    expect(screen.getByText(/bukan pengganti bertanya kepada kyai/)).toBeInTheDocument();
    expect(screen.getByText(/Keterbatasan masa uji coba/)).toBeInTheDocument();
    expect(screen.getByText(/bukan layanan resmi NU/)).toBeInTheDocument();
  });

  it("renders the 'Bagaimana Ky.ai bekerja' page without claiming NU affiliation", () => {
    render(<TentangPage />);

    expect(screen.getByRole("heading", { level: 1, name: "Bagaimana Ky.ai bekerja" })).toBeInTheDocument();
    for (const heading of [
      "1. Pustakawan, bukan mufti",
      "2. Sumber bertingkat",
      "3. Diperiksa manusia",
      "4. Dua mode jawaban",
      "5. Tidak ada manipulasi",
      "6. Keterbatasan",
    ]) {
      expect(screen.getByRole("heading", { name: heading })).toBeInTheDocument();
    }
    expect(screen.getAllByText(/merujuk tradisi keilmuan NU/).length).toBeGreaterThan(0);
    expect(screen.getByText(/bukan layanan resmi NU/)).toBeInTheDocument();
    expect(screen.getByText("Penjelasan umum dari AI.")).toBeInTheDocument();
  });
});
