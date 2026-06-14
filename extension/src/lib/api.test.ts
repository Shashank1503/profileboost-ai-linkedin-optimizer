import { afterEach, describe, expect, it, vi } from "vitest";

import { api } from "./api";

afterEach(() => {
  vi.restoreAllMocks();
});

function mockFetchOnce(body: unknown) {
  return vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(body), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    })
  );
}

describe("refine api", () => {
  it("posts an instruction to the refine endpoint", async () => {
    const spy = mockFetchOnce({
      recommendation: {
        id: "abc",
        section: "about",
        action: "enhance",
        issue: "thin",
        suggestion: "Revised.",
        original_suggestion: "Original.",
        rationale: "",
        priority: "high",
        discoverability_impact: "high",
      },
      thread: [
        { role: "user", content: "add keyword" },
        { role: "assistant", content: "Revised." },
      ],
    });
    const resp = await api.refineRecommendation("abc", "add keyword");
    expect(resp.recommendation.suggestion).toBe("Revised.");
    expect(resp.thread).toHaveLength(2);
    const [url, init] = spy.mock.calls[0];
    expect(url).toContain("/recommendations/abc/refine");
    expect(init?.method).toBe("POST");
    expect(JSON.parse(init?.body as string)).toEqual({ instruction: "add keyword" });
  });

  it("fetches a recommendation thread", async () => {
    const spy = mockFetchOnce({
      recommendation: { id: "abc", suggestion: "x", original_suggestion: "x" },
      thread: [],
    });
    await api.getRefineThread("abc");
    expect(spy.mock.calls[0][0]).toContain("/recommendations/abc/thread");
  });

  it("reverts a recommendation", async () => {
    const spy = mockFetchOnce({ id: "abc", suggestion: "Original.", original_suggestion: "Original." });
    const rec = await api.revertRecommendation("abc");
    expect(rec.suggestion).toBe("Original.");
    const [url, init] = spy.mock.calls[0];
    expect(url).toContain("/recommendations/abc/revert");
    expect(init?.method).toBe("POST");
  });
});
