# Contract · Marketplace review and recovery

[Administrator stories](../spec.md#user-scenarios--testing) · [Subscription rules](subscriptions.md) · [Queue semantics](delivery.md) · [Existing command binding](../../093-optional-plugin-dependencies/contracts/marketplace.md)

## Where the information belongs

Keep the marketplace list compact. Reuse Settings → Plugins, the existing plugin details, confirmation dialog and recovery controls. Show information directly within the relevant section of the open details. Keep access and delivery information out of list cards and the global application frame.

- **Subscriber details** group declared rules by source. Show effective status per rule, blocking reason, the explicitly selected or wildcard dimensions, receiver, current public matches, future coverage, sensitive channel or level warnings and effective starts for active matches. One list with a missing event displays one inactive rule and the missing name. Two rules may show different results.
- **Provider details** identify affected subscribers in this organization and their new or lost access. A blocked disable still shows its effects. A source may have no incoming subscriptions of its own.
- **Confirmation** shows the before and after state returned by that preview. Show why access changes, affected subscribers and distinct pending counts. Separate an incompatible input from a stopped process. A compatible repair explains that the queue is preserved.
- **Change of dependency kind** identifies required → optional or optional → required. Even with identical receiver paths, show the number of positions losing their original permission. A compatible repair under the same permission keeps its pending work.
- **Recovery** shows the actual queue head, writer, age, attempts, retry state, safe error and eligible actions. If another source is ahead, explain the wait. Show retained counts and reasons after a revocation even with an empty queue. A closed attempt with a lost reply may already have saved its effect.

Use existing components in `web/components/PluginsPage.tsx`, `PluginEffects.tsx`, `JournalAccess.tsx` and `EventStatus.tsx` with `web/app/plugins.ts` and `web/lib/{eventAccess,eventStatus}.ts`. Keep journal authorization separate. Use the existing design tokens and production icons. Preserve focus, readable long names, keyboard navigation, compact screens and disabled actions in read-only tabs. Read the installed Next.js guide specified by [web/AGENTS.md](../../../packages/maxitor/maxitor-core/web/AGENTS.md) before editing the client.

## API changes

Use the [current routes](../../../packages/maxitor/maxitor-core/maxitor/core/server.py) with additive typed results. Keep existing required fields, ordinary dependency blockers, journal consent and event-free responses compatible. Generate protocol schemas from the action contracts.

| Route under `/api/v1` | Additions to the existing contract |
| --- | --- |
| `GET /organizations/{code}/plugins/{passport_id}` | Project current rule statuses under the existing event details. Include both directions and visible organization-scoped sources. Never list hidden private offers or another organization's installations. |
| `POST /plugins/preview` | Keep `code`, `passport_id` and `operation`. Supply `event_effects` for the relevant sides even on disable or refusal. Use `refusal = pending_events` and empty `review` when optional work would be stranded. Keep required blockers and cycles distinct. |
| `POST /plugins/install`, `/retry`, `/enable`, `/disable` | Existing command and tab-bound confirmation. Event-only changes also require proof. On stale or blocked requests return conflict, no change and a safe reason. Refresh the preview before another attempt. |
| `GET /organizations/{code}/plugins/events/status` | Add the head source, actual dispatch state and `can_skip` to the queue view. Include bounded `resolutions` by subscriber, source, reason and count within retention. Keep the disabled-extension response compatible. |
| `POST /plugins/events/skip` | Keep `code`, `subscriber`, `event_id` and `position`. Return the existing `stopped` and `fact_id` only for a valid decision or its authorized idempotent repeat. |
| `GET /events/status` | Existing operator diagnostics and role only. This route cannot grant an organization action. |

The event effect contains writer, subscriber, release-relative rule ordinal, receiver and filters, current and proposed status, concrete matches and a safe reason. Summarize blockers once per source and subscriber across rules. `affected` is the union of unresolved positions that cannot continue. `in_flight` is a subset, never added to that count again. Transient unavailability of the inspection binding is a retryable refusal when verification is needed. It cannot stand for zero.

After two overlapping endings, report the outcome of each position under its first committed decision. For [Story 3.8](../spec.md#user-story-3--change-a-connection-without-losing-pending-work-p1) show one access revocation and two subscriber-period endings if revocation committed first. For the reverse order show three subscriber-period endings. Report zero manual skips in both cases.

Example of the new fields in a blocked preview, omitting unchanged fields and rule breakdowns. Two queued positions and one outstanding request prevent disabling the source.

```json
{
  "refusal": "pending_events",
  "review": "",
  "event_effects": [
    {
      "writer": "io.github.bystrovmaxim.notes",
      "subscriber": "io.test.optional-observer",
      "affected": 3,
      "in_flight": 1,
      "reason": "provider_disabled"
    }
  ]
}
```

## Confirmation

1. Verify actor, current administrator membership, session, organization, operation and writable tab with the existing coordinators. Compute current and proposed selections under the guards. Catalog visibility does not determine active routing. Page filters and pagination must not hide an affected subscriber.
2. Extend `InspectPluginChangeAction` and `ReviewPluginChangeAction` with the same canonical event effects. Bind the existing proof to release identities, digests, selection and approval periods, concrete effective changes and stable pending evidence. Include relevant queue append boundaries and a digest of affected IDs, positions and periods when losing coverage. Do not sign changing ages, display labels, response times, raw delivery content or secrets.
3. Return no usable proof for a blocked command. On submission, first check for current blockers, then compare the proof with current facts. A changed affected position, including a new position after a zero preview, requires a fresh review. A prior zero proof must not become usable after an intervening block and drain. Recheck immediately before committing under the exclusive guard. Cancel, stale review and transaction failure never schedule a later switch.
4. For queued installation, retain #142's comparison of selections at attempt start and final activation. Recompute the event effects for both with the pinned reviewed release and scoped approval evidence. Reject a change in authorization or affected work. A new subscription alone cannot acquire old work. Use the existing controlled handover for replacement tests. No general browser update command is introduced.

## Intervention

Require the exact failing first unresolved position in the current organization, evidence of an attempted send that failed or timed out, current access and a fresh authorized tab at confirmation. A pending earlier access loss, an unattempted item, an unrelated queue, a revoked period or a stale identity fails closed. Neither lookup errors nor an initial in-flight call qualify. The browser must respect server `can_skip`. The server repeats all checks regardless of the button state.

Offer cancel and the existing “Skip further delivery attempts” action. Explain that previously dispatched work can finish. Preserve the decision, actor, event identity, position and existing independently authorized journal evidence exactly once. A manual skip never closes a link. An automatic revocation neither requests confirmation nor fabricates a skip. Never expose payload values, signing material, credentials, stack traces or raw extension errors.
