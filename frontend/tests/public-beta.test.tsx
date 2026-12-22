import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import AdminOpsPage from "@/app/admin/page";
import PrivacyPage from "@/app/privacy/page";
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
  it("gates /admin behind Bearer JWT auth, renders live health/stats/metrics, triggers embedding sync, and links to /admin/review", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      const method = init?.method ?? "GET";

      if (url.endsWith("/health")) {
        return makeJsonResponse({
          status: "ok",
          service: "Ky.ai",
          version: "0.8.0",
          environment: "production",
          default_madhhab: "shafii",
          supported_madhhabs: ["hanafi", "maliki", "shafii", "hanbali"],
          timestamp: "2026-12-23T00:00:00Z",
        });
      }
      if (url.endsWith("/health/db")) {
        return makeJsonResponse({
          status: "ok",
          database: "connected",
          dialect: "postgresql",
          pgvector_enabled: true,
          latency_ms: 3.1,
          timestamp: "2026-12-23T00:00:00Z",
        });
      }
      if (url.endsWith("/api/v1/admin/stats")) {
        return makeJsonResponse(MOCK_STATS);
      }
      if (url.endsWith("/api/v1/admin/metrics")) {
        return makeJsonResponse(MOCK_METRICS);
      }
      if (url.endsWith("/api/v1/admin/ingestion/embeddings/sync") && method === "POST") {
        return makeJsonResponse(MOCK_SYNC_RESULT);
      }
      return makeJsonResponse({}, false, 404);
    });

    render(<AdminOpsPage />);

    // Initially locked behind auth gate
    expect(screen.getByTestId("admin-ops-auth-gate")).toBeInTheDocument();
    expect(screen.queryByTestId("admin-ops-dashboard")).not.toBeInTheDocument();

    const tokenInput = screen.getByLabelText("Bearer JWT Token");
    expect(tokenInput).toHaveAttribute("type", "password");
    fireEvent.change(tokenInput, { target: { value: "jwt-admin-token-xyz" } });
    fireEvent.click(screen.getByRole("button", { name: "Open Admin Operations" }));

    await waitFor(() => {
      expect(screen.getByTestId("admin-ops-dashboard")).toBeInTheDocument();
    });

    // Verify Bearer header sent to /api/v1/admin/stats
    const statsCall = fetchSpy.mock.calls.find(([u]) => String(u).endsWith("/api/v1/admin/stats"));
    expect((statsCall?.[1]?.headers as Record<string, string>)["Authorization"]).toBe(
      "Bearer jwt-admin-token-xyz",
    );

    // Health, stats, and metrics rendered
    expect(screen.getByText(/Healthy \(v0\.8\.0/i)).toBeInTheDocument();
    expect(screen.getByText(/Connected \(3\.1 ms · pgvector active\)/i)).toBeInTheDocument();
    expect(screen.getByText("20 / 25")).toBeInTheDocument();
    expect(screen.getByText("128")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Open Reviewer Queue/i })).toHaveAttribute(
      "href",
      "/admin/review",
    );

    // Trigger embedding sync
    fireEvent.click(screen.getByRole("button", { name: "Sync Embeddings" }));
    await waitFor(() => {
      expect(screen.getByTestId("embedding-sync-banner")).toBeInTheDocument();
    });
    expect(screen.getByTestId("embedding-sync-banner")).toHaveTextContent(
      /models\/gemini-embedding-2.*2 updated, 18 skipped, 0 failed/i,
    );
  });

  it("renders Public Beta Privacy Policy with data minimization and Gemini API disclosure", () => {
    render(<PrivacyPage />);

    expect(screen.getByRole("heading", { name: "Privacy Policy" })).toBeInTheDocument();
    expect(screen.getAllByText(/Google Gemini API/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/immutable internal audit log/i)).toBeInTheDocument();
  });

  it("renders Public Beta Terms & Scholarly Disclaimer with non-mufti and abstention policies", () => {
    render(<TermsPage />);

    expect(
      screen.getByRole("heading", { name: /Terms of Use & Scholarly Disclaimer/i }),
    ).toBeInTheDocument();
    expect(screen.getByText(/not an autonomous mufti/i)).toBeInTheDocument();
    expect(screen.getByText(/not a substitute for consulting qualified ulama/i)).toBeInTheDocument();
    expect(screen.getByText(/Public Beta Limitations/i)).toBeInTheDocument();
  });
});
