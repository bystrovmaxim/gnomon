"use client";

import { tabContext } from "@maxitor/panel/collaboration";
import * as actions from "@/app/users";
export * from "@/app/users";

function bound<A extends unknown[], R>(action: (tab: {binding: string; revision: number}, ...args: A) => Promise<R>) {
  return (...args: A) => action(tabContext(), ...args);
}

export const sendInvitation = bound(actions.sendInvitation);
export const resendInvitation = bound(actions.resendInvitation);
export const withdrawInvitation = bound(actions.withdrawInvitation);
export const setWhoMayInvite = bound(actions.setWhoMayInvite);
export const blockUser = bound(actions.blockUser);
export const unblockUser = bound(actions.unblockUser);
export const setAdministrator = bound(actions.setAdministrator);
export const setJobTitle = bound(actions.setJobTitle);
