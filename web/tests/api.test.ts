import { describe, expect, it, vi } from "vitest";
import { API_URL, ApiError, api } from "@/lib/api";
import { jsonResponse } from "./fixtures";

describe("api client", () => {
  it("sends the token and the query string", async () => {
    const fetchMock = vi.fn<(url: string, init: RequestInit) => Promise<Response>>(async () => jsonResponse([]));
    vi.stubGlobal("fetch", fetchMock);
    await api.sites("tok");
    await api.forecast(25.3, 51.5);
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe(`${API_URL}/sites`);
    expect((init.headers as Record<string, string>).Authorization).toBe("Bearer tok");
    expect(fetchMock.mock.calls[1][0]).toBe(`${API_URL}/forecast?lat=25.3&lon=51.5`);
    expect((fetchMock.mock.calls[1][1].headers as Record<string, string>).Authorization).toBeUndefined();
  });

  it("uses the server's error message", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse({ detail: "wrong email or password" }, 401)));
    await expect(api.login("a@b.co", "x")).rejects.toEqual(new ApiError(401, "wrong email or password"));
  });

  it("turns validation errors into one readable line", async () => {
    const detail = [{ loc: ["body", "password"], msg: "String should have at least 10 characters" }];
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse({ detail }, 422)));
    await expect(api.register("a@b.co", "short")).rejects.toThrow("password: String should have at least 10 characters");
  });

  it("reports a network failure as status 0", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    const err = await api.mapTimes().catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(0);
  });

  it("handles 204 No Content", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse(null, 204)));
    await expect(api.deleteSite("tok", 3)).resolves.toBeUndefined();
  });
});
