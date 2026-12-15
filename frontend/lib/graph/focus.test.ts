import { describe, expect, it } from "vitest";
import { graphFocusTarget, shouldRefitAfterResize } from "./focus";

describe("graph symbol focus", () => {
  it("waits until an expanded symbol is present in the flow state", () => {
    expect(graphFocusTarget("symbol-1", null, undefined, 286, 150)).toBeNull();
    expect(graphFocusTarget("symbol-1", null, { x: 10, y: 20 }, 286, 150)).toEqual({
      id: "symbol-1", x: 153, y: 95,
    });
  });

  it("does not recenter a node after the user has already focused or dragged it", () => {
    expect(graphFocusTarget("symbol-1", "symbol-1", { x: 80, y: 90 }, 286, 150)).toBeNull();
    expect(graphFocusTarget(null, "symbol-1", { x: 80, y: 90 }, 286, 150)).toBeNull();
  });

  it("does not refit the entire graph when resizing to show a node inspector", () => {
    expect(shouldRefitAfterResize("symbol-1")).toBe(false);
    expect(shouldRefitAfterResize(null)).toBe(true);
  });
});
