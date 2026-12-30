// The viewer's presentation imports these bindings only in the public example document.
// Each document owns a graph workspace, a sidebar and an in-memory service list.
import { useSyncExternalStore } from "react";
import type { DiagramInput, DiagramReader } from "gnomon-graph-viewer";
import { createWorkspace } from "gnomon-graph-viewer/workspace";
import type { HistoryVersion, OpenedHistory } from "../../../../maxitor-web/client/src/api/history";
import type { RecentRecord } from "../../../../maxitor-web/client/src/lib/serviceUrlHistory";
import type { SidebarMemory } from "../../../../maxitor-web/client/src/lib/sidebarMemory";
import { useCurrentPage, usePageSetting } from "../../../../maxitor-web/client/src/lib/pageSettings";
import { createDiagramReader } from "./diagramFixtures";

export type { HistoryVersion, OpenedHistory, ProposalState } from "../../../../maxitor-web/client/src/api/history";
export { describeRecent } from "../../../../maxitor-web/client/src/lib/serviceUrlHistory";

export const viewerWorkspace = createWorkspace();
viewerWorkspace.cardFields = {open:false};
viewerWorkspace.useCurrentPage = useCurrentPage;
viewerWorkspace.usePageSetting = usePageSetting;

export function viewerReader(input: DiagramInput): DiagramReader {
  const read = createDiagramReader();
  return (request, signal) => read({
    ...request, input:{...request.input, source:input.source === "viewer" ? "sample" : input.source},
  }, signal);
}

export function versionsFor({A, B}: {A:string; B:string}): HistoryVersion[] {
  return [
    {sha:"ed08652af9b75876c76ade18638f2253a3070126", date:A, tags:[], nodes:1504, edges:2087, source:"A",
      message:"Record active extensions and enforce plugin requirements."},
    {sha:"a438beaa427d452da370222c35a4da4901ad451b", date:B, tags:[], nodes:1843, edges:2514, source:"B",
      message:"Align event schemas, release checks and browser fixtures with the shipped plugins."},
  ];
}

const service = "https://demo.invalid";
export const getAppInfo = async () => ({version:"demo", build:"sample"});
export async function loadGraph(address: string) {
  if (address !== service) throw new Error("Use https://demo.invalid to open the sample graph.");
}
export async function openHistory(_address: string, _key: string): Promise<OpenedHistory> {
  throw new Error("Use https://demo.invalid to open the sample graph.");
}
export const keyFor = (_name: string) => "";
export function rememberKey(_name: string, _key: string) {}

let recent: RecentRecord[] = [{address:service, kind:"service"}];
export const getRecent = () => recent;
export function removeRecent(address:string) { recent = recent.filter(item => item.address !== address); }
export function pushServiceUrl(address:string) {
  if (address === service) recent = [{address, kind:"service"}];
}
export function pushRecent(record:RecentRecord) {
  if (record.kind === "service") pushServiceUrl(record.address);
}

let rail = false;
let sidebar: SidebarMemory = {open:[], changedOnly:false};
export const readSidebarRail = () => rail;
export function writeSidebarRail(next:boolean) { rail = next; }
export const readSidebarMemory = () => sidebar;
export function writeSidebarMemory(next:SidebarMemory) { sidebar = next; }

let small = true;
const subscribers = new Set<() => void>();
function subscribe(listener: () => void) {
  subscribers.add(listener);
  return () => { subscribers.delete(listener); };
}
export function useSmallPointsShown() { return useSyncExternalStore(subscribe, () => small); }
export function setSmallPointsShown(value:boolean) {
  small = value;
  subscribers.forEach(update => update());
}
