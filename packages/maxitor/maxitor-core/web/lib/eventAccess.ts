/** The same consent applies to today's coverage and to newly installed writers. */
export const grantScope = "Event Log will receive every organization event captured by the core and all enabled plugins, including future writers, all levels (info, warning and critical) and all channels (business, debug, security, compliance and error). Only this organization’s administrators may read the journal.";
export const journalId = "io.github.bystrovmaxim.event-log";

export function canApprove(checked: boolean, reviewedDigest: string, current: string) {
  return checked && !!current && reviewedDigest === current;
}

export function coverageLabel(capture: boolean) {
  return capture ? "Captures events" : "Coverage gap · this version does not publish organization events";
}
