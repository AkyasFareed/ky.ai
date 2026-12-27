import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import AdminReviewPage from "@/app/admin/review/page";
import type { CurrentActor, LoginResponse } from "@/lib/auth";

const SESSION_KEY = "kyai.admin.session";

const LOGIN_OK: LoginResponse = {
  access_token: "issued-session-token",
  token_type: "bearer",
  expires_in: 3600,
  reviewer: {
    id: "22222222-2222-2222-2222-222222222222",
    email: "fulan@example.test",
    display_name: "Fulan",
    honorific: "KH.",
    institution: "PP Tebuireng",
    expertise: "Fiqih Syafi'i",
    role: "scholar_reviewer",
    is_active: true,
    last_login_at: null,
  },
};

const ME: CurrentActor = {
  actor_id: "reviewer:22222222-2222-2222-2222-222222222222",
  actor_type: "reviewer_session",
  display_name: "Fulan",
  roles: ["scholar_reviewer"],
  can_verify_scholarly_attribution: true,
  reviewer: LOGIN_OK.reviewer,
};

function json(payload: unknown, status = 200): Response {
  return { ok: status >= 200 && status < 300, status, json: async () => payload } as Response;
}

function emptyQueue() {
  return json({ items: [], total: 0, limit: 50, offset: 0 });
}

beforeEach(() => window.sessionStorage.clear());
afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllEnvs();
  window.sessionStorage.clear();
});

describe("Masuk (login without tokens)", () => {
  it("shows a simple email + password form and the backend 401 message", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      if (String(input).endsWith("/api/v1/auth/login")) {
        return json(
          { error: { code: "unauthorized", message: "Email atau kata sandi salah.", request_id: "r" } },
          401,
        );
      }
      return json({}, 404);
    });
    render(<AdminReviewPage />);

    expect(await screen.findByTestId("admin-login")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Masuk" })).toBeInTheDocument();
    expect(screen.queryByText(/Bearer/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/JWT/i)).not.toBeInTheDocument();
    expect(screen.queryByText("Mode pengembang")).not.toBeInTheDocument();

    const password = screen.getByLabelText("Kata sandi");
    expect(password).toHaveAttribute("type", "password");
    fireEvent.click(screen.getByRole("button", { name: "Tampilkan" }));
    expect(password).toHaveAttribute("type", "text");
    fireEvent.click(screen.getByRole("button", { name: "Sembunyikan" }));
    expect(password).toHaveAttribute("type", "password");

    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "fulan@example.test" } });
    fireEvent.change(password, { target: { value: "salah-sekali" } });
    fireEvent.click(screen.getByRole("button", { name: "Masuk" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Email atau kata sandi salah.");
    const loginCall = fetchSpy.mock.calls.find(([u]) => String(u).endsWith("/auth/login"));
    expect(JSON.parse(String(loginCall?.[1]?.body))).toEqual({
      email: "fulan@example.test",
      password: "salah-sekali",
    });
    expect(window.sessionStorage.getItem(SESSION_KEY)).toBeNull();
  });

  it("explains when login is not configured on the server (503)", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
      json({ error: { code: "login_not_configured", message: "Login reviewer belum dikonfigurasi." } }, 503),
    );
    render(<AdminReviewPage />);
    fireEvent.change(await screen.findByLabelText("Email"), { target: { value: "a@b.test" } });
    fireEvent.change(screen.getByLabelText("Kata sandi"), { target: { value: "x" } });
    fireEvent.click(screen.getByRole("button", { name: "Masuk" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Fitur masuk belum diatur di server");
  });

  it("signs in, greets the reviewer, uses the session token, and Keluar clears it", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/login")) return json(LOGIN_OK);
      if (url.endsWith("/api/v1/auth/me")) return json(ME);
      if (url.endsWith("/reviewers/directory")) return json({ items: [] });
      if (url.includes("/ingestion/staging?")) return emptyQueue();
      return json({}, 404);
    });
    render(<AdminReviewPage />);

    fireEvent.change(await screen.findByLabelText("Email"), { target: { value: "fulan@example.test" } });
    fireEvent.change(screen.getByLabelText("Kata sandi"), { target: { value: "kata-sandi-benar" } });
    fireEvent.click(screen.getByRole("button", { name: "Masuk" }));

    expect(await screen.findByTestId("admin-greeting")).toHaveTextContent(
      "Assalamu'alaikum, KH. Fulan",
    );
    expect(JSON.parse(window.sessionStorage.getItem(SESSION_KEY) ?? "{}").auth).toEqual({
      mode: "bearer",
      token: "issued-session-token",
    });
    await waitFor(() => expect(screen.getByTestId("review-queue-empty")).toBeInTheDocument());
    const queueCall = fetchSpy.mock.calls.find(([u]) => String(u).includes("/ingestion/staging?"));
    expect((queueCall?.[1]?.headers as Record<string, string>).Authorization).toBe(
      "Bearer issued-session-token",
    );
    // Token is never rendered.
    expect(screen.queryByText(/issued-session-token/)).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Keluar" }));
    expect(await screen.findByTestId("admin-login")).toBeInTheDocument();
    expect(window.sessionStorage.getItem(SESSION_KEY)).toBeNull();
  });

  it("ends the session on 401 with 'Sesi berakhir, silakan masuk lagi'", async () => {
    window.sessionStorage.setItem(
      SESSION_KEY,
      JSON.stringify({ auth: { mode: "bearer", token: "expired" }, expiresAt: null }),
    );
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/me")) return json(ME);
      if (url.endsWith("/reviewers/directory")) return json({ items: [] });
      if (url.includes("/ingestion/staging?")) {
        return json({ error: { code: "unauthorized", message: "Sesi tidak valid." } }, 401);
      }
      return json({}, 404);
    });
    render(<AdminReviewPage />);

    expect(await screen.findByText("Sesi berakhir, silakan masuk lagi.")).toBeInTheDocument();
    expect(screen.getByTestId("admin-login")).toBeInTheDocument();
    expect(window.sessionStorage.getItem(SESSION_KEY)).toBeNull();
  });

  it("offers the collapsed developer key only in development builds", async () => {
    vi.stubEnv("NODE_ENV", "development");
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/me")) {
        return json({ ...ME, actor_id: "configured_admin", actor_type: "admin_api_key", display_name: null, roles: ["admin"], can_verify_scholarly_attribution: false, reviewer: null });
      }
      if (url.endsWith("/reviewers/directory")) return json({ items: [] });
      if (url.includes("/ingestion/staging?")) return emptyQueue();
      return json({}, 404);
    });
    render(<AdminReviewPage />);

    fireEvent.click(await screen.findByText("Mode pengembang"));
    const keyInput = screen.getByLabelText("Kunci admin pengembang");
    expect(keyInput).toHaveAttribute("type", "password");
    fireEvent.change(keyInput, { target: { value: "dev-secret-key" } });
    fireEvent.click(screen.getByRole("button", { name: "Masuk dengan kunci pengembang" }));

    expect(await screen.findByTestId("admin-greeting")).toHaveTextContent("Pengembang");
    const meCall = fetchSpy.mock.calls.find(([u]) => String(u).endsWith("/auth/me"));
    expect((meCall?.[1]?.headers as Record<string, string>)["X-Admin-API-Key"]).toBe("dev-secret-key");
  });
});
