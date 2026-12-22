import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Footer } from "@/components/layout/Footer";
import { Header } from "@/components/layout/Header";
import { SystemStatusCard } from "@/components/status/SystemStatusCard";
import HomePage from "@/app/page";

describe("Sprint 1 Frontend Rendering", () => {
  it("renders Header and Footer with platform identity and default madhhab", () => {
    render(
      <>
        <Header />
        <Footer />
      </>,
    );

    expect(screen.getByText("Islamic AI")).toBeInTheDocument();
    expect(screen.getByText(/Default Madhhab: Shafi'i/i)).toBeInTheDocument();
    expect(screen.getByText(/Accuracy over answer completion/i)).toBeInTheDocument();
  });

  it("renders SystemStatusCard with healthy backend and pgvector status", () => {
    render(
      <SystemStatusCard
        initialHealth={{
          apiReachable: true,
          databaseReachable: true,
          api: {
            status: "ok",
            service: "Islamic AI",
            version: "0.1.0",
            environment: "test",
            default_madhhab: "shafii",
            supported_madhhabs: ["hanafi", "maliki", "shafii", "hanbali"],
            timestamp: "2026-12-20T00:00:00Z",
          },
          database: {
            status: "ok",
            database: "connected",
            dialect: "postgresql",
            pgvector_enabled: true,
            latency_ms: 4.2,
            timestamp: "2026-12-20T00:00:00Z",
          },
        }}
      />,
    );

    expect(screen.getByText(/Healthy \(v0\.1\.0\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Connected \(4\.2 ms · pgvector active\)/i)).toBeInTheDocument();
  });

  it("renders SystemStatusCard unavailable state cleanly when API is unreachable", () => {
    render(
      <SystemStatusCard
        initialHealth={{
          apiReachable: false,
          databaseReachable: false,
          api: null,
          database: null,
        }}
      />,
    );

    expect(screen.getAllByText("Unavailable")).toHaveLength(2);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders HomePage with all four Sunni madhhabs and Shafi'i marked default", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new Error("offline"));

    render(<HomePage />);

    expect(screen.getByRole("heading", { name: "Islamic AI" })).toBeInTheDocument();
    expect(screen.getByText("Shafi'i (Default)")).toBeInTheDocument();
    expect(screen.getByText("Hanafi")).toBeInTheDocument();
    expect(screen.getByText("Maliki")).toBeInTheDocument();
    expect(screen.getByText("Hanbali")).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getAllByText("Unavailable")).toHaveLength(2);
    });
  });
});
