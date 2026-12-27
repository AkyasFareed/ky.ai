import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Footer } from "@/components/layout/Footer";
import { Header } from "@/components/layout/Header";
import { SystemStatusCard } from "@/components/status/SystemStatusCard";
import HomePage from "@/app/page";

describe("Sprint 1 Frontend Rendering", () => {
  it("renders Header and Footer in plain Indonesian with a small reviewer link", () => {
    render(
      <>
        <Header />
        <Footer />
      </>,
    );

    expect(screen.getByText("Ky.ai")).toBeInTheDocument();
    expect(screen.getByText(/Madzhab Syafi'i · Merujuk tradisi keilmuan NU/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Tanya Ky.ai" })).toHaveAttribute("href", "/ask");
    expect(screen.getByRole("link", { name: "Cari di Kitab" })).toHaveAttribute("href", "/search");
    expect(screen.getByRole("link", { name: "Masuk Reviewer" })).toHaveAttribute(
      "href",
      "/admin/review",
    );
    expect(screen.getByText(/mengutip kitab, bukan berfatwa/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Bagaimana Ky.ai bekerja" })).toHaveAttribute(
      "href",
      "/tentang",
    );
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

  it("renders HomePage with a question box that opens the chat and example chips", () => {
    render(<HomePage />);

    expect(
      screen.getByRole("heading", { level: 1, name: /Ky.ai — Tanya Fiqih dari Kitab/ }),
    ).toBeInTheDocument();
    const input = screen.getByLabelText("Tulis pertanyaan Anda");
    expect(input).toHaveAttribute("name", "q");
    expect(input.closest("form")).toHaveAttribute("action", "/ask");
    expect(screen.getByRole("link", { name: "Apa saja yang membatalkan wudhu?" })).toHaveAttribute(
      "href",
      `/ask?q=${encodeURIComponent("Apa saja yang membatalkan wudhu?")}`,
    );
    expect(screen.getByText("Pustakawan, bukan mufti")).toBeInTheDocument();
    expect(screen.queryByText(/resmi NU/)).not.toBeInTheDocument();
  });
});
