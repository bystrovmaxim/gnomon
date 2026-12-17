/** The same consent applies to today's coverage and to newly installed writers. */
export const grantScope = "Event Log receives all new events from Maxitor and enabled plugins, including future plugins. This covers every level and channel, including security and debug. The journal stores all fields sent by plugins, including names and identifiers when supplied.";
export const journalId = "io.github.bystrovmaxim.event-log";

export function canApprove(checked: boolean, reviewedDigest: string, current: string) {
  return checked && !!current && reviewedDigest === current;
}

export function coverageLabel(capture: boolean) {
  return capture ? "Sends events" : "No event support";
}

export function sourceName(writer: string, titles?: ReadonlyMap<string, string>) {
  return writer === "core" ? "Maxitor" : titles?.get(writer) ?? writer;
}
