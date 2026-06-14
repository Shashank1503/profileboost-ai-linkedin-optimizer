import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";

import { RefineThread } from "./RefineThread";
import { api, BackendError } from "../../lib/api";
import type { Recommendation } from "../../lib/types";

vi.mock("../../lib/api", () => {
  class BackendError extends Error {}
  return {
    BackendError,
    api: {
      getRefineThread: vi.fn(),
      refineRecommendation: vi.fn(),
      revertRecommendation: vi.fn(),
    },
  };
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

function rec(suggestion: string): Recommendation {
  return {
    id: "abc",
    section: "about",
    action: "enhance",
    issue: "thin",
    suggestion,
    original_suggestion: "Original.",
    rationale: "",
    priority: "high",
    discoverability_impact: "high",
  };
}

describe("RefineThread", () => {
  it("shows the revised suggestion and notifies the parent", async () => {
    vi.mocked(api.getRefineThread).mockResolvedValue({
      recommendation: rec("Original."),
      thread: [],
    });
    vi.mocked(api.refineRecommendation).mockResolvedValue({
      recommendation: rec("Revised text."),
      thread: [
        { role: "user", content: "add keyword" },
        { role: "assistant", content: "Revised text." },
      ],
    });
    const onRevised = vi.fn();
    render(<RefineThread recId="abc" onRevised={onRevised} />);

    fireEvent.change(screen.getByPlaceholderText(/platform engineering/i), {
      target: { value: "add keyword" },
    });
    fireEvent.click(screen.getByRole("button", { name: /refine/i }));

    expect(await screen.findByText("Revised text.")).toBeTruthy();
    await waitFor(() => expect(onRevised).toHaveBeenCalledWith("Revised text."));
  });

  it("rolls back the optimistic message and shows an error when refine fails", async () => {
    vi.mocked(api.getRefineThread).mockResolvedValue({
      recommendation: rec("Original."),
      thread: [],
    });
    vi.mocked(api.refineRecommendation).mockRejectedValue(new BackendError("boom"));
    const onRevised = vi.fn();
    render(<RefineThread recId="abc" onRevised={onRevised} />);

    const input = screen.getByPlaceholderText(/platform engineering/i) as HTMLInputElement;
    fireEvent.change(input, { target: { value: "do x" } });
    fireEvent.click(screen.getByRole("button", { name: /refine/i }));

    expect(await screen.findByText("boom")).toBeTruthy();
    // The optimistic user bubble is removed once the call fails.
    expect(screen.queryByText("do x")).toBeNull();
    expect(onRevised).not.toHaveBeenCalled();
    // The instruction is restored so the user can retry it.
    await waitFor(() => expect(input.value).toBe("do x"));
  });
});
