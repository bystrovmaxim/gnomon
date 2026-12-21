# Settings → Plugins · Removal contract

[Plan](../plan.md) · [Approved scenarios](../spec.md#design-approval) · [Open the prototype](../mockup/index.html)

Proposed additive contract in [server.py](../../../packages/maxitor/maxitor-core/maxitor/core/server.py) and [the web server actions](../../../packages/maxitor/maxitor-core/web/app/plugins.ts). The existing operations install, retry, enable, disable, drop and revoke retain their contracts. All examples use a disposable organization.

## Authority

Route both POSTs below through `WriteAuthCoordinator` in `register_http`. Keep the session on the server. Pass the current `x-maxitor-tab` and `x-maxitor-tab-revision` through the existing web client. Require `AccountRole`, current administrator status in the resolved organization, a writable live tab and a fresh selection. Keep the validated tab identity and integer revision together in the action context. Recheck under the [acceptance guards](admission.md#confirmation). A read-only viewer may see permitted historical information. Following, past and comparison modes cannot submit removal.

## Review

Extend `POST /api/v1/plugins/preview` and `PreviewPluginChangeAction` with operation `remove`. Require the actual installation ID for this operation. Resolve it from the server's list. A newly installed copy with the same passport cannot satisfy an earlier review.

```json
{
  "code": "alpha",
  "passport_id": "io.github.bystrovmaxim.notes",
  "installation_id": "05bf47b7-44b2-45ab-93aa-66982755de62",
  "operation": "remove"
}
```

Return the existing release, effects, reference uses, event effects, pending count and review proof. Add a removal section only for this operation.

| Field | Meaning |
| --- | --- |
| `organization`, `installation_id`, `name`, `title`, `state` | Authenticated organization name, exact installed identity, confirmation string, display label and state. The release version stays at the top level. |
| `required_by` | All blocking installations in deterministic passport order, each with passport, display title and state. Include installation and removal in progress. |
| `lost_calls` | Optional connections that were available before removal and would be lost. Each pair identifies the consumer and provider by passport. |
| `lost_pages`, `surviving_pages` | Visible pages of the affected plugins, with the navigation ID, title and owner. Include descendants of a disappearing attachment. Independent pages and their data remain available. |
| `reference_status` | `clear`, `in_use`, `release_pending` or `unverified`. Show only permitted participant summaries. No hidden object titles, keys, counts or proof internals. |
| `closing_deliveries`, `closing_in_flight` | Recipient positions that will close and the subset awaiting acknowledgement. They are separate from blocking `pending_events` for continuing recipients. |
| `storage_status` | `verified`, `unverified` or `unavailable`. The scope is all data managed by Maxitor for this installation. External data and backups remain with their owners. No database or path names. |
| `managed`, `external`, `storage_notice` | For verified storage, indicate whether the reviewed versions include managed data, external storage or both. When the scope is uncertain, both flags are false and the notice explains that coverage is unknown. |
| `reasons` | All applicable safe refusal codes in decision order. The first is also available as `refusal` at the top level. A verified scope can still carry `removal_unavailable` if the installer cannot accept removal work. |

For a known refusal, return a safe reason and `review=""` to preserve the existing string field. Reject an empty proof on confirmation. Aggregate applicable blockers without hiding a required dependent behind another error. Never present an unavailable check as clear. Classify `effects` by lost features and surviving features. Keep the existing approved copy and layout for ordinary cases. Use the existing explanation area to distinguish managed data from external records. For mixed or external storage the explanation must say that only Maxitor-managed data is erased, backups are untouched and the plugin owner handles external cleanup. Limit any empty-start promise to managed data.

## Confirm

Add `POST /api/v1/plugins/remove` → `RemovePluginAction`. Its frozen parameters require the same organization code, passport, installation ID, exact typed name and opaque review from the removal preview. An illustrative request after a permitted review follows. Supply the returned proof as received.

```json
{
  "code": "alpha",
  "passport_id": "io.github.bystrovmaxim.notes",
  "installation_id": "05bf47b7-44b2-45ab-93aa-66982755de62",
  "name": "notes",
  "review": "<opaque proof returned by preview>"
}
```

Compare the submitted name with the registry value exactly, including case and whitespace. Reject blank, partial, padded, display-title and different-plugin input. The public adapter must not normalize the input. A typing error may be corrected in place. A matching confirmation consumes the review before the final checks. On a subsequent refusal discard it and obtain a new review, even if the blocker clears. Preserve the existing mutation response convention. Return HTTP 200 after committing acceptance. Do not wait for a batch, a row count or a delivery acknowledgement.

```json
{"state":"removing"}
```

A duplicate submission against an already removing or removed installation cannot start work. Return a conflict and refresh the list. If the reply was lost, read the current installation by ID. Never automatically resubmit against the next installation.

| Response | Result in the page |
| --- | --- |
| Existing session, tab or membership refusal | Clear pending intent. Use read-only or access-lost treatment. Respect existing indistinguishable absence responses. |
| Invalid shape or `name_mismatch` | Show the inline correction. No state transition. |
| 409 `needed_by`, `reference_in_use`, `reference_release_pending`, `pending_events` | Refresh the safe summary. Name authorized dependents and identify the existing resolution route. No automatic disable, detach, skip or forced release. |
| 409 `stale_review`, `not_removable` or `storage_unverified` | Discard proof and input. Reopen the current review only on request. Require a new decision. |
| Unavailable reference, storage or delivery inspection | Return the existing temporary refusal convention with a safe reason. Offer Check again. Do not issue a proof or delete anything. |

## List and history

Extend `GET /api/v1/organizations/{code}/plugins` via `ListPluginsAction`. Add the stable `installation_id` to installed and historical records. Keep existing fields and filters. Include a nullable `removal` object only for an accepted removal. A dropped failed installation retains the ordinary history row without this object.

| State | `removal` values |
| --- | --- |
| `removing` | Requester display name, `requested_at`, `completed_at=null`, `remaining_records` as a nonnegative integer or null, `resumed` from recovery evidence. |
| `removed` | Requester, request and completion times from the original history, verified zero. Reading history does not count the fresh installation's records. |

Perform one bounded, batched count request for the visible removing IDs. Keep this read outside the lifecycle transaction. Match replies to the exact IDs and discard stale responses. Failure shows unknown progress, leaving every other card usable. A zero observed while still removing never implies completion. Reuse polling while work is pending. No new public worker route.

## Interaction

1. Keep the installed tab first. In [PluginsPage](../../../packages/maxitor/maxitor-core/web/components/PluginsPage.tsx), open the existing Details panel for an enabled or disabled installation. Place Review removal inside it. Disable keeps data. Preserve dependency, event and reference details there.
2. Use the approved checking, blocked or confirmation sheet. Show the organization, version, losses including drafts and revisions, and affected features. The exact-name input starts blank. The prototype's ready state exists only for inspection. Escape and Cancel restore focus, discard proof and typed value, and make no mutation. Do not mirror this value, proof or submission into Follow, URLs, telemetry or persistent drafts.
3. On acceptance, refresh navigation and open views, remove access in every affected tab, and keep the progress row in Settings. No cancel or install shortcut during removal. Distinguish resumed, unknown and completed states. Leave unrelated views usable. Use installation-specific keys and room anchors so a later copy cannot receive a stale action.
4. After completion, show the original row under Removed. Reuse marketplace eligibility and any required approvals. Refresh data and history after a new installation. Never relabel a failed Drop as data erasure.
5. Exercise the approved 22 states at both sizes, keyboard navigation, focus restoration, long names and 320 × 640. Use existing panel controls, tokens, production icons and reading rules. Any additional screen or material redesign requires the maintainer's approval before UI work.
