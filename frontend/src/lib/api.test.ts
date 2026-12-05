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

  it("surfaces domain errors without treating the route as missing", async () => {
    mockFetch(404, { detail: "Unknown source_id: SRC-404" });
    const err = await request("/api/rollback").catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).message).toBe("Unknown source_id: SRC-404");
    expect((err as ApiError).unavailable).toBe(false);
  });

  it.each([
    [404, { detail: "Not Found" }],
    [405, { detail: "Method Not Allowed" }],
    [404, undefined],
  ])("explains missing routes (%i)", async (status, body) => {
    mockFetch(status, body);
    const err = (await request("/api/log?limit=5").catch((e: unknown) => e)) as ApiError;
    expect(err.message).toBe("Endpoint /api/log is not available on the backend yet");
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
