import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  cookiesMock: vi.fn(),
  redirectMock: vi.fn(),
}));

vi.mock("next/headers", () => ({
  cookies: mocks.cookiesMock,
}));

vi.mock("next/navigation", () => ({
  redirect: mocks.redirectMock,
}));

describe("認証ユーティリティ", () => {
  beforeEach(() => {
    vi.resetModules();
    process.env.NEXT_PUBLIC_API_URL = "http://api.example.test";
    mocks.cookiesMock.mockReturnValue({
      getAll: () => [
        { name: "access_token", value: "token-1" },
        { name: "role", value: "ADMIN" },
      ],
    });
    mocks.redirectMock.mockImplementation((path: string) => {
      throw new Error(`redirect:${path}`);
    });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    delete process.env.NEXT_PUBLIC_API_URL;
  });

  it("Cookieを認証確認APIへ転送してユーザーを返す", async () => {
    const user = { user_id: "u1", employee_id: "EMP001", role_id: "ADMIN" };
    const fetchMock = vi.fn(async () => jsonResponse({ user }));
    vi.stubGlobal("fetch", fetchMock);

    const { requireAuth } = await import("@/lib/auth");

    await expect(requireAuth()).resolves.toEqual(user);
    expect(fetchMock).toHaveBeenCalledWith(
      "http://api.example.test/auth/me",
      expect.objectContaining({
        method: "GET",
        headers: {
          Cookie: "access_token=token-1; role=ADMIN",
        },
        cache: "no-store",
      }),
    );
  });

  it("認証失敗時は本文をログに残してログイン画面へリダイレクトする", async () => {
    const consoleError = vi.spyOn(console, "error").mockImplementation(() => {});
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => ({
        ok: false,
        status: 401,
        text: () => Promise.resolve("Unauthorized"),
      })),
    );

    const { requireAuth } = await import("@/lib/auth");

    await expect(requireAuth()).rejects.toThrow("redirect:/");
    expect(consoleError).toHaveBeenCalledWith("Auth failed:", 401);
    expect(consoleError).toHaveBeenCalledWith("Unauthorized");
    expect(mocks.redirectMock).toHaveBeenCalledWith("/");
  });
});

function jsonResponse(body: unknown, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: () => Promise.resolve(body),
  };
}
