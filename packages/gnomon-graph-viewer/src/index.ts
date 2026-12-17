import manifest from "../release.json";

export * from "./contract";
export { Diagram, type DiagramProps, tools } from "./shared/Diagram";
export type { DiagramSelection } from "./model/diagramSelection";
export type { SavedView } from "./shared/diagramSurface";
export type * from "./model/compare";
export type * from "./model/domainUseCaseDiagram";
export type * from "./model/erd";
export type * from "./model/eventsExplorer";
export type * from "./model/lifecycleFiniteAutomaton";
export type * from "./model/map";
export type * from "./model/sidebar";

export const release = Object.freeze({
  name: manifest.name, version: manifest.version, contract: manifest.contract, sha256: manifest.sha256,
});
