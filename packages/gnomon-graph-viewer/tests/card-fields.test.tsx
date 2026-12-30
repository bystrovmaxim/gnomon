import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { createRegion, type DiagramInput } from "../src/contract";
import { ElementCard } from "../src/shared/ElementCard";
import { drawingReads, ReadContext } from "../src/shared/reads";
import { createWorkspace, WorkspaceContext, type Workspace } from "../src/shared/workspace";

const input: DiagramInput = {
  version: 1, generation: 0, instance: "test", region: "main", source: "sample",
  scope: { kind: "erd", qualifier: null }, revisions: { mode: "one", revision: "B" },
};

function card(workspace: Workspace) {
  const subject = {
    key: "card", ref: { kind: "node" as const, id: "table" }, title: "Order", detail: "Table",
    nodeId: null, change: null, fields: [{ name: "total" }], at: { x: 0, y: 0 },
  };
  return render(<WorkspaceContext.Provider value={workspace}>
    <ReadContext.Provider value={drawingReads(createRegion(input, vi.fn()), workspace)}>
      <ElementCard subject={subject} newer="B" onClose={vi.fn()} onEnter={vi.fn()} onLeave={vi.fn()} />
    </ReadContext.Provider>
  </WorkspaceContext.Provider>);
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  localStorage.clear();
});

it("keeps card fields in the current example only, without touching saved browser preferences", () => {
  localStorage.setItem("maxitor:cardFieldsOpen", "1");
  const read = vi.spyOn(Storage.prototype, "getItem");
  const write = vi.spyOn(Storage.prototype, "setItem");
  const first = createWorkspace();
  first.cardFields = { open: false };
  const page = card(first);
  expect(screen.queryByTestId("card-field")).toBeNull();
  fireEvent.click(screen.getByTestId("card-fields-toggle"));
  page.unmount();
  const next = card(first);
  expect(screen.getByTestId("card-field")).toBeTruthy();
  next.unmount();
  const second = createWorkspace();
  second.cardFields = { open: false };
  card(second);
  expect(screen.queryByTestId("card-field")).toBeNull();
  expect(read).not.toHaveBeenCalled();
  expect(write).not.toHaveBeenCalled();
});
