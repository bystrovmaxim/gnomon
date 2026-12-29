import type { Installed } from "@/lib/plugins-client";

/** Completion is recorded by the installer. Even an observed zero may precede the final check. */
export function PluginRemovalStatus({ row, orgName }: { row: Installed; orgName: string }) {
  const history = row.removal;
  if (row.state === "removing") {
    const count = history?.remaining_records;
    const label = count == null ? "Progress unavailable. Checking again…" :
      count.toLocaleString("en-US") + (count === 1 ? " record left" : " records left");
    return <>
      <div className="progress-label" role="status">{label}{history?.resumed && " · Resumed"}{count === 0 && " · Verifying removal…"}</div>
      <p className="desc">Removal continues in the background. You can leave this page.</p>
    </>;
  }
  if (row.state !== "removed") return null;
  if (!history?.completed_at) return <div className="pmeta">Removed from {orgName} · History kept</div>;

  const completed = new Date(history.completed_at);
  return <>
    <div className="pmeta">Removed from {orgName}{history.requested_by && " by " + history.requested_by} · {" "}
      <time dateTime={history.completed_at} title={completed.toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short", timeZone: "UTC" }) + " UTC"}>
        {completed.toLocaleDateString("en-GB", { dateStyle: "medium", timeZone: "UTC" })}
      </time>
    </div>
    <p className="desc">The installation record remains. Its Maxitor-managed data and past versions were erased.</p>
  </>;
}
