"use client";

import { tabContext } from "@maxitor/panel/collaboration";
import * as actions from "@/app/plugins";
import { removalConfirmation } from "@/lib/plugin-removal";
export * from "@/app/plugins";

function bound<A extends unknown[], R>(action: (tab: {binding: string; revision: number}, ...args: A) => Promise<R>) {
  return (...args: A) => action(tabContext(), ...args);
}

export const pluginDetails = bound(actions.pluginDetails);
export const inspectReferences = bound(actions.inspectReferences);
export const retryReference = bound(actions.retryReference);
export const repairReference = bound(actions.repairReference);
export const grantJournal = bound(actions.grantJournal);
export const revokeJournal = bound(actions.revokeJournal);
export const skipDelivery = bound(actions.skipDelivery);
export const previewPluginChange = bound(actions.previewPluginChange);
export const changePlugin = bound(actions.changePlugin);
export const previewPluginRemoval = bound(actions.previewPluginRemoval);
export async function removePlugin(code: string, passportId: string, installationId: string, name: string, review: string) {
  try {
    return await actions.removePlugin(tabContext(), code, passportId, installationId, name, review);
  } catch {
    // The browser may have lost the server action's reply after the core accepted the request.
    return removalConfirmation(() => actions.listPlugins(code, ""), passportId, installationId);
  }
}
export const addPrivatePlugin = bound(actions.addPrivatePlugin);
export const uploadPrivatePlugin = bound(actions.uploadPrivatePlugin);
