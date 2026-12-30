import { notFound } from "next/navigation";
import { findEntry } from "@/components/design-system/catalog";
import { Example } from "@/components/design-system/examples";
import { bindingFor, statesFor, validState } from "@/components/design-system/scenarios";

export default async function ExamplePage({params, searchParams}: {
  params: Promise<{id: string}>;
  searchParams: Promise<{sample?: string | string[]}>;
}) {
  const {id} = await params;
  const entry = findEntry(id);
  if (!entry) notFound();
  const state = (await searchParams).sample ?? statesFor(entry)[0];
  if (typeof state !== "string" || !validState(entry, state)) notFound();
  return <Example key={id + "/" + state} renderer={bindingFor(entry).renderer} entry={entry.id} state={state}/>;
}
