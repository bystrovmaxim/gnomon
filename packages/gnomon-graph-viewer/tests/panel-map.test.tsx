import { cleanup, render, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { createRegion, type DiagramInput } from "../src/contract";
import { MapViewer } from "../src/map/MapViewer";
import { panelControls } from "../src/panel/tools";
import { drawingReads, ReadContext } from "../src/shared/reads";
import { createWorkspace, WorkspaceContext } from "../src/shared/workspace";

vi.mock("@maxitor/panel", () => ({ usePanelQuery: () => ({ "map-kinds": "1" }) }));
vi.mock("../src/map/mapEngine", () => ({ MapEngine: { create: async () => ({ setView() {}, destroy() {} }) } }));

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

it("applies a panel filter once even while the viewer would defer a map legend update", async () => {
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({} as WebGLRenderingContext);
  const input: DiagramInput = {
    version: 1, generation: 0, instance: "panel", region: "main", source: "sample",
    scope: { kind: "interchange_graph" }, revisions: { mode: "one", revision: "B" },
  };
  const changed = vi.fn();
  const workspace = panelControls(createWorkspace(undefined, changed), "map");
  workspace.panel = true;
  const reader = vi.fn().mockResolvedValue({
    state: "ready", types: ["Entity", "EntityField"], type_colours: {}, chains: [[], ["Entity"]],
    areas: [], bundles: [], shared: [],
  });
  render(<WorkspaceContext.Provider value={workspace}>
    <ReadContext.Provider value={drawingReads(createRegion(input, reader), workspace)}>
      <MapViewer />
    </ReadContext.Provider>
  </WorkspaceContext.Provider>);
  await waitFor(() => expect(changed.mock.calls).toEqual([[{ disabled_node_types: ["Entity"] }]]));
});
