import { tabWriteHeaders } from "@maxitor/panel/collaboration";

export type ObjectRef = { type: string; key: string; lifetime: string };
export type Choice = { target: ObjectRef; title: string; author: string };
export type Link = {
  relation: string;
  owner: string;
  slot: { id: string; key: string; version: number };
  target: ObjectRef | null;
  label: string;
  title?: string | null;
  pending?: boolean;
};
export type Card = {
  source: ObjectRef;
  author: string;
  title: string;
  text: string;
  caption: string;
  slots: Link[];
};
export type Destination = { owner: string; panel: { path: string; query: Record<string, string> } };
export type Change = { operation_id: string; outcome: "saved" | "pending" | "cancelled" };

export class Refused extends Error {
  constructor(readonly status: number, readonly reason: string) { super("Link unavailable"); }
}

export async function request<T>(path: string, method = "GET", body?: unknown, signal?: AbortSignal): Promise<T> {
  const response = await fetch(path, {
    method, signal, cache: "no-store", credentials: "same-origin", redirect: "error",
    headers: { ...tabWriteHeaders(), ...(body === undefined ? {} : { "content-type": "application/json" }) },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    const data = await response.json().catch(() => null);
    throw new Refused(response.status, data?.error ?? "");
  }
  return response.json();
}

export function same(a: ObjectRef | null, b: ObjectRef) {
  return a?.lifetime === b.lifetime && a.key === b.key && a.type === b.type;
}

export const kindOf = (entry: Link) => entry.relation === "related_task" ? "task" : "note";
