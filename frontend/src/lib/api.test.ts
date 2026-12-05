import { afterEach, describe, expect, it, vi } from "vitest";

import { api, ApiError, API_BASE_URL, request, unwrapList } from "./api";

function mockFetch(status: number, body: unknown) {
  const fn = vi.fn(async () =>
    new Response(body === undefined ? "" : JSON.stringify(body), { status }),
  );
  vi.stubGlobal("fetch", fn);
  return fn;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("request", () => {
  it("parses JSON responses", async () => {
    mockFetch(200, { status: "ok" });
    await expect(request("/api/health")).resolves.toEqual({ status: "ok" });
  });

  it("sends JSON bodies for POST requests", async () => {
    const fetchMock = mockFetch(200, { source_id: "SRC-002", preview: true });
    await api.rollback("SRC-002", true);
    expect(fetchMock).toHaveBeenCalledWith(
      `${API_BASE_URL}/api/rollback`,
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ source_id: "SRC-002", preview: true }),
        headers: { "Content-Type": "application/json" },
      }),
    );
  });

  it("surfaces FastAPI error details", async () => {
    mockFetch(404, { detail: "Unknown source_id: SRC-404" });
    const err = await request("/api/rollback").catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).message).toBe("Unknown source_id: SRC-404");
    expect((err as ApiError).unavailable).toBe(true);
  });

  it("explains missing routes", async () => {
    mockFetch(405, undefined);
    const err = (await request("/api/verify").catch((e: unknown) => e)) as ApiError;
    expect(err.message).toContain("not available");
    expect(err.unavailable).toBe(true);
  });

  it("reports an unreachable backend as offline", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new TypeError("Failed to fetch");
      }),
    );
    const err = (await request("/api/graph").catch((e: unknown) => e)) as ApiError;
    expect(err.offline).toBe(true);
    expect(err.unavailable).toBe(false);
  });

  it("URL-encodes path parameters", async () => {
    const fetchMock = mockFetch(200, { fact_id: "a/b" });
    await api.blame("a/b");
    expect(fetchMock).toHaveBeenCalledWith(`${API_BASE_URL}/api/blame/a%2Fb`, expect.anything());
  });
});

describe("unwrapList", () => {
  it("accepts bare arrays and wrapped lists", () => {
    expect(unwrapList([1, 2], ["entries"])).toEqual([1, 2]);
    expect(unwrapList({ entries: [3] }, ["entries"])).toEqual([3]);
    expect(unwrapList({ other: 1 }, ["entries"])).toEqual([]);
    expect(unwrapList(null, ["entries"])).toEqual([]);
  });
});
