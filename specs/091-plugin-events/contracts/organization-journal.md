# Organization Event Log and the Now scale

[Specification](../spec.md#user-scenarios--testing) · [Grant and credential boundaries](authority.md) · [History reference](../../../docs/plugins/history.md) · [Worked example](../events-guide.md#what-you-can-see-and-undo)

## Scope and grant

One organization can grant its Event Log installation access to the shared journal. The source set is the core plus **every plugin enabled for that organization**, including writers added later. Cover all typed organization events across event names, channels and levels. The first two Notes events are useful examples. Neither an ordinary wildcard subscription nor the platform operator's diagnostics gives journal access.

1. The reviewed `io.github.bystrovmaxim.event-log` package declares one `events.journal` receiver and the delivery extension requirement. It needs no Notes dependency. Reserve journal mode for that identity. Reject ordinary subscription keys inside this mode and any attempt to request the grant via `from: any`, graph edges, service credentials or a plugin-supplied role.
2. The core's installation plan shows the requesting release, the digest, the organization, current writers, future writers and all channels including debug and security. Require an explicit, initially unselected administrator approval for the journal. Validate the same principal and writable tab on confirmation. Deny forged approval, wrong organization and stale release. Store approval for the exact installation and reviewed release. Cancellation leaves the existing selection unchanged.
3. A release change requires renewed approval of the replacement digest. Keep an uninterrupted authorized period only on a compatible handover with approval and verified pending data. An ordinary enablement after a gap starts a fresh period. Revocation ends delivery and access to rows, points, bars, details and cached views. Require a new grant to reopen. Previously saved results follow the plugin's existing storage lifecycle. Do not backfill the gap.
4. Enforce eligibility in the core, at dispatch and at the journal read boundary. For journal reads and deliveries, the core verifies the current grant and active release under the lifecycle guard. Bind the resulting authorization to this organization and installation. Refuse an obsolete grant even if a prior short-lived token has not expired. Revalidate protected reads through a scoped core decision. Clear protected state on authorization loss or organization change.

## Revoking access in open tabs

1. End the grant under the lifecycle guard. From commit, refuse new reads and deliveries under the withdrawn grant, including direct history calls and requests using an unexpired proof. Retain saved entries.
2. After commit, call [`PresenceRegistryController.invalidate`](../../../packages/maxitor/maxitor-core/maxitor/core/presence/registry.py) for the affected organization, as [disabling a plugin](../../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/disable_plugin_action.py) already does. A failed withdrawal sends no notification. The existing permissions change signal (`4411`) prompts each connected tab to recheck access, including Follow.
3. During the [frame's access check](../../../packages/maxitor/maxitor-core/web/components/frame/Frame.tsx), unmount the protected panel and its history view. Discard rows, titles, counts, selection, milestones, cached bars and cards. Ignore completions from the old view even after rapid reapproval. Use the normal frame lifecycle without a full tab reload or changes to the scale, its cache or the history protocol.
4. Recheck the [readable page](../../../packages/maxitor/maxitor-core/maxitor/core/presence/page_access.py) against the current tree and grant on reconnect. Keep the journal hidden pending authorization. When denied, return to an allowed page. Back, saved links and Follow must pass the same checks. A new grant requires fresh reads before showing saved data.

## Capture all writers without widening ordinary delivery

Build a catalog from the loaded typed domain events of each core and plugin release. Include name, field types and organization binding for the journal. A type's presence in this catalog does **not** offer it for ordinary delivery. Use the existing `sends` contract exclusively for ordinary recipients. The organization grant adds one protected route for a safe summary. A plugin can emit a journal fact without declaring a public subscription contract.

- Use the SDK machine factory in each managed writer, including plugins that send no public events. Enable the capture path when the selected extension supports the journal. Derive the writer and version from verified process identity. Resolve the organization from trusted action context or the catalog's declared organization field for an off-address core fact. A shared service account, sign-in outside an organization or unlabeled text line cannot select an organization.
- Record each eligible typed business, security, debug or compliance fact once with one source id. The writer sends its public data only for a declared ordinary offer. For a journal-only event submit an identity, name, channel, level, trusted organization and source time, with no raw fields. Separate journal metadata from ordinary payload validation. Never turn an invalid ordinary event into an accepted journal entry by retrying it as metadata.
- At acceptance resolve grant, writer and subscriber from the authoritative registry. Check that writing time is at or after the start of the current grant and both applicable enablement periods. Close old grant periods even after missed transitions. Allocate one position in the existing per-organization Event Log queue in the same transaction as ordinary fan-out and acceptance. If no grant exists, allocate no journal copy. A repeat or extra ordinary match can never produce another row.
- Use a fixed sanitized `JournalEvent` carrying original id, authenticated source, source event name, writing time, channel, level, queue position, acknowledged mark and optional reviewed display details. Keep original titles for Notes additions and renames only. General events, including `InvitationAcceptedEvent`, get metadata alone. No invitee, invitation identifiers, raw payload, draft body, secret, unmasked address or user-supplied HTML. Keep the projection separate from the full copy sent to an ordinary authorized receiver.
- Use the same queue, retry, idempotence and retention rules as [ordinary deliveries](delivery.md). The journal receiver commits its receipt and one versioned `event_log_entries` record together. Never journal the journal transport's own intake, health, acknowledgement, render or retry diagnostics. Keep those signals operational. An independently emitted organization fact such as a manual skip is a new event and must be recorded once. Exercise the idle system after a delivery to prove no self-sustaining loop.
- Resolve coverage at startup, plugin activation and version changes. A legacy writer that lacks the capture path cannot be reconstructed from old logs. Preserve its existing operation, flag the affected source and gap in Plugins and Event Log, and require a compatible writer build to restore complete coverage. Test every enabled writer on the target release, including a storage-free writer and a writer with no ordinary sends. A run with an uncovered source cannot pass the all-writer acceptance check.

## One native history

Use the existing `PanelPage.history` setup and [gateway source](../../../packages/maxitor/maxitor-core/web/components/scale/source.ts). Follow the existing [Notes history setup](../../../packages/maxitor-plugin-template/web/app/%5Borg%5D/notes/history.ts) and [action registration](../../../packages/maxitor-plugin-template/src/maxitor_notes/app.py). The plugin supplies `history` to `PanelPage`, registers its three GET actions in its own adapter and uses `useMoment()` for the selected moment. The scale reads these actions on demand. There is no event write to Now. Keep the core scale, `@maxitor/panel`, SDK history format 2 and gateway history routing unchanged. Make access decisions at grant, panel admission and plugin reads, outside the scale. Keep the Event Log page as the single list of saved events. Do not draw a second timeline, persist a parallel history or read the delivery queue for display.

```json
{
  "bars": "event_log_bars",
  "milestones": "list_event_milestones",
  "card": "event_milestone_card",
  "kinds": {
    "core_event": {"tone":"blue","look":"filled","lead":"solid","term":"Core event","def":"An organization event recorded by the core."},
    "plugin_event": {"tone":"purple","look":"filled","lead":"solid","term":"Plugin event","def":"An organization event recorded by an enabled plugin."}
  }
}
```

Keep a bounded set of source kinds regardless of how many event types are installed. Use the original type name and source in the point and card. For the first read-only release support the standard single-moment view, historical links and Now. No new comparison or mutation controls are required by this change. Continue using existing frame controls and production assets.

Expose three authenticated read actions under `GET /p/event_log/api/{organization}/history/<action>`. Use the same administrator and grant checks as the page. Never use the delivery role for reads. Fetch the range from authorized saved entries, independently of list pagination.

| Action | Input and result |
| --- | --- |
| `event_log_bars` | Use `from_at`, `to_at` and `width` in seconds. Delegate to the SDK's `bars_of` convention over entry version openings. Each new journal row contributes one addition, even when its source fact was a rename. Zero changed and removed journal rows for these append-only events. Omit empty bars. |
| `list_event_milestones` | Return one stable point per saved id in the requested interval with `id`, `at`, short `ref`, safe `title` and `kind`. Sort by the saved moment with the queue position as tie-breaker. Different events at nearby display pixels keep their distinct ids. Preserve every point when zooming or reloading. |
| `event_milestone_card` | Accept `id` and the selected `at` when present. Verify visibility then return standard text and field blocks for source, name, original time, saved time, channel, level and approved detail. Refuse a future, unknown or foreign identifier without leaking existence. |

The saved moment is the subscriber's organization change time, taken inside the transaction. Return the version opening `event_log_entries_versions.valid_from_at` as `saved_at`. Use this time for point selection, milestones and bars. The [standard history index](../data-model.md#plugin-results) supports these interval queries. The source time is informational. A delayed fact must never move the past underneath a bookmarked moment. At Now refresh rows, bars and milestones on the same watermark within five seconds of persistence. Selecting a point puts its saved moment into the address and selects the matching card. Back, reload and returning to Now use the standard navigation. A past view makes no writes, acknowledgements, replays or skips.

## Acceptance

With both plugins enabled before approval in story 5, compare four saved ids with four distinct milestone ids and a sum of four additions at multiple zoom widths. Open each card, choose the second point, reload the two-row view, then return to four rows at Now. Verify close timestamps, a point at the end of an interval, a delayed arrival, a retry, withheld approval, revocation during a pending delivery and stale card links. In a separate run, connect a writer after approval and verify the core installation or enablement event and subsequent plugin events exactly once by id. Ordinary subscribers still see only declared direct sources. A user in another organization and a non-administrator learn no names, titles, cards or counts.
