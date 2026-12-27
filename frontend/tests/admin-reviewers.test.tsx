import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import AdminReviewersPage from "@/app/admin/reviewers/page";
import type { CurrentActor, ReviewerProfile } from "@/lib/auth";

function json(payload: unknown, status = 200): Response {
  return { ok: status >= 200 && status < 300, status, json: async () => payload } as Response;
}

const EXISTING: ReviewerProfile = {
  id: "33333333-3333-3333-3333-333333333333",
  email: "hasan@example.test",
  display_name: "Hasan",
  honorific: "Ust.",
  institution: "PP Lirboyo",
  expertise: "Fiqih",
  role: "curator",
  is_active: true,
  last_login_at: null,
};

function actor(role: "admin" | "curator"): CurrentActor {
  return {
    actor_id: "reviewer:aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
    actor_type: "reviewer_session",
    display_name: "Pemilik",
    roles: [role],
    can_verify_scholarly_attribution: false,
    reviewer: null,
  };
}

beforeEach(() => {
  window.sessionStorage.setItem(
    "kyai.admin.session",
    JSON.stringify({ auth: { mode: "bearer", token: "tok" }, expiresAt: null }),
  );
});
afterEach(() => {
  vi.restoreAllMocks();
  window.sessionStorage.clear();
});

describe("Kelola Reviewer", () => {
  it("is admin-only", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) return json(actor("curator"));
      return json({ items: [] });
    });
    render(<AdminReviewersPage />);
    expect(await screen.findByTestId("reviewers-admin-only")).toHaveTextContent("hanya untuk admin");
  });

  it("adds a scholar reviewer with plain role explanations and deactivates after confirmation", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      const method = init?.method ?? "GET";
      if (url.endsWith("/auth/me")) return json(actor("admin"));
      if (url.endsWith("/reviewers/directory")) return json({ items: [] });
      if (url.endsWith("/api/v1/admin/reviewers") && method === "GET") return json({ items: [EXISTING], total: 1 });
      if (url.endsWith("/api/v1/admin/reviewers") && method === "POST") {
        const body = JSON.parse(String(init?.body));
        return json({ ...EXISTING, id: "new-id", email: body.email, display_name: body.display_name, honorific: body.honorific, role: body.role }, 201);
      }
      if (url.endsWith(`/api/v1/admin/reviewers/${EXISTING.id}`) && method === "PATCH") {
        return json({ ...EXISTING, is_active: false });
      }
      return json({}, 404);
    });
    render(<AdminReviewersPage />);

    expect(await screen.findByText("Ust. Hasan")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "+ Tambah reviewer" }));

    expect(screen.getByText(/Admin teknis tidak boleh memeriksa isi hukum/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/Nama lengkap/), { target: { value: "Fulan" } });
    fireEvent.change(screen.getByLabelText("Gelar / sapaan"), { target: { value: "KH." } });
    fireEvent.change(screen.getByLabelText("Lembaga / pesantren"), { target: { value: "PP Tebuireng" } });
    fireEvent.change(screen.getByLabelText(/Email untuk masuk/), { target: { value: "fulan@example.test" } });
    fireEvent.click(screen.getByLabelText(/Reviewer Ilmiah \(kyai\/ustadz\)/));
    fireEvent.change(screen.getByLabelText(/Kata sandi awal/), { target: { value: "sandi-awal-123" } });
    fireEvent.change(screen.getByLabelText("Pernyataan konflik kepentingan"), { target: { value: "Tidak ada." } });
    fireEvent.click(screen.getByRole("button", { name: "Simpan reviewer" }));

    expect(await screen.findByText("Akun KH. Fulan berhasil dibuat.")).toBeInTheDocument();
    const post = fetchSpy.mock.calls.find(([, i]) => i?.method === "POST");
    expect(JSON.parse(String(post?.[1]?.body))).toEqual({
      email: "fulan@example.test",
      display_name: "Fulan",
      honorific: "KH.",
      institution: "PP Tebuireng",
      expertise: null,
      role: "scholar_reviewer",
      password: "sandi-awal-123",
      conflict_of_interest_statement: "Tidak ada.",
    });

    const row = screen.getAllByTestId("reviewer-row").find((r) => r.textContent?.includes("Ust. Hasan"))!;
    fireEvent.click(within(row).getByRole("button", { name: "Nonaktifkan" }));
    fireEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Ya, nonaktifkan" }));
    await waitFor(() => expect(within(row).getByText("Nonaktif")).toBeInTheDocument());
    const patch = fetchSpy.mock.calls.find(([, i]) => i?.method === "PATCH");
    expect(JSON.parse(String(patch?.[1]?.body))).toEqual({ is_active: false });
  });
});
