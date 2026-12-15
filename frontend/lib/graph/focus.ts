export type GraphPosition = { x: number; y: number };

/** A resize caused by opening the inspector must not undo selected-node focus. */
export function shouldRefitAfterResize(selectedId: string | null) {
  return selectedId === null;
}

/** Return a viewport target once the selected node is present in the current flow state. */
export function graphFocusTarget(
  selectedId: string | null,
  lastFocusedId: string | null,
  position: GraphPosition | null | undefined,
  width: number,
  height: number,
) {
  if (!selectedId || selectedId === lastFocusedId || !position) return null;
  return {
    id: selectedId,
    x: position.x + width / 2,
    y: position.y + height / 2,
  };
}
