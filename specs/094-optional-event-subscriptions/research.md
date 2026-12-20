# Research · Optional sources and accepted work

[Plan](plan.md) · [Decisions confirmed with the maintainer](spec.md#clarifications) · [Issue #143](https://github.com/bystrovmaxim/gnomon/issues/143)

This review covers the code at `b9a41695`. The decisions below are implementation choices for the approved behavior. They describe checks to run during implementation.

## 1. Which declaration survives all the way to installation?

**Decision.** Use [passport 6](../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/schemas/plugin-passport-6.schema.json) and its existing optional dependency flag. Use the ordered `events.receives` entries as the units of validation. Return structural errors separately from a compatibility report for each candidate release. An actual connection requires the selected release and the organization decision.

**Evidence.** [Plugin requirements](../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/plugin_requirements.py) and [subscription checks](../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/events/subscription.py) currently exclude optional sources. The latter uses every known in-range release for a required source and checks that every receiver alternative is used. Ignoring an absent source there would falsely reject valid input unions. The [CLI](../../packages/maxitor/maxitor-web/maxitor/web/plugin_check.py) and [installed inventory](../../packages/maxitor/maxitor-core/maxitor/core/plugins/event_inventory.py) must supply the same dependency facts. The [registry writer](../../packages/maxitor/maxitor-core/maxitor/core/plugins/event_registry.py) already preserves subscription ordinal, filters and receiver schema. Graph edges alone lose the grouping of an explicit list.

**Alternatives.** Another passport format would duplicate existing fields. Requiring an available writer blocks independent installation. Combining public offers across versions can approve a contract that no selected release implements. A missing compatible alternative can defer optional access, never the structural checks or required-source validation.

## 2. What persists across a release change?

**Decision.** Keep the #142 direct connection derived. Record only intervals of effective optional event coverage in the registry. Track a concrete event, channel, level and input kind for the two installations. Preserve an interval while equivalent coverage continues. Stamp its opaque identity on the private delivery. Evaluate explicit lists as a whole before expanding them into matches.

**Evidence.** [ENABLED_PERIODS and event_directory](../../packages/maxitor/maxitor-core/maxitor/core/plugins/storage/plugin_event_storage.py) follow adjacent enabled releases of an installation and recognize required edges. A subscriber can stay enabled across a gap in one rule. [RouteEventAction](../../packages/maxitor-extension-events/src/maxitor_events/actions/route_event_action.py) currently compares the writing time with installation starts and prefers an event-name wildcard in an overlap. A new wildcard must not broaden an older event's projection.

**Alternatives.** The later of the two installation starts misses a withdrawal at 10:10 and restoration at 10:20. A release ID or ordinal resets unaffected work on reorder. Reconstructing both histories and every offer per submission puts lifecycle costs on the hot path. A queue per rule would lose the subscriber's cross-source order.

## 3. Where can the system refuse the change?

**Decision.** Compute the affected scope in both directions, inspect original queue inputs inside the extension without writes and include the result in the existing review. Repeat under the exclusive organization guard at the actual switch. Use a durable core decision and idempotent extension reconciliation for an already confirmed revocation.

**Evidence.** [InspectPluginChangeAction](../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/inspect_plugin_change_action.py) binds interactive review. [ReviewPluginChangeAction](../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/review_plugin_change_action.py) reconstructs asynchronous effects. [ControlledHandoverAction](../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/controlled_handover_action.py) checks incoming work of the replacement. It also needs outbound effects on other subscribers. [InspectPendingAction](../../packages/maxitor-extension-events/src/maxitor_events/actions/inspect_pending_action.py) can currently close older periods during inspection. [EventsStorage.end_period](../../packages/maxitor-extension-events/src/maxitor_events/storage/events_storage.py) with no journal generation matches all ordinary sources of a subscriber period.

**Alternatives.** A passive drain followed by automatic disable contradicts answer 1. A target-only check misses a provider leaving. Treating revocation as a skip would fabricate an administrator action on an unattempted position. Mutating the extension before the registry commits leaves irreversible closures if the change rolls back.

## 4. How does review see a request that is still running?

**Decision.** Retain nonblocking ownership per queue position across the bounded HTTP call. Use the shared deployment and organization guards through dispatch, release the transaction while awaiting the receipt, and settle only the exact current attempt under fresh guards. Keep transactional SDK receipts and the original delivery identity.

**Evidence.** [DeliverEventsAction](../../packages/maxitor-extension-events/src/maxitor_events/actions/deliver_events_action.py) holds the head and shared lifecycle lock while [ReceiverGateway](../../packages/maxitor-extension-events/src/maxitor_events/gateways/receiver_gateway.py) awaits a reply for up to 30 seconds. An exclusive change can wait until that very position disappears. PostgreSQL ownership can span short transactions because the [AOA PostgreSQL manager](../../external/aoa/packages/aoa-action-machine/src/aoa/action_machine/resources/postgres/postgres_storage.py) retains one connection for its unit of work. [Worker tests](../../packages/maxitor-extension-events/tests/test_delivery_worker.py) require another worker to reclaim a dead owner's head immediately.

**Alternatives.** Holding the organization guard until the response hides the pending count. Releasing every lock before dispatch permits a send after revocation. A timer-only lease delays recovery on process death. A queued background task alone does not prove transmission started. Use a session advisory claim, a transport handoff barrier and a durable attempt ID. The worker must release its claim on cancellation and before returning a connection to the pool.

## 5. Which authority can end access?

**Decision.** Only a verified core decision ends an optional period. Derive access from [direct connection resolution](../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/resolve_plugin_connections_action.py), exact selected contracts and existing approvals. Model a confirmed involuntary loss as an internal lifecycle input. Exercise it through a trusted test fixture. No new approval UI or public edit endpoint.

**Evidence.** The existing explicit [journal revocation](../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/revoke_journal_action.py) protects the separate journal. Its [policy](../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/events/journal_policy.py) excludes ordinary subscriptions. [DeliveryTokenAction](../../packages/maxitor/maxitor-core/maxitor/core/actions/delivery_token_action.py) checks the enabled subscriber and current receiver, but has no original optional period. The installer sees only scoped approval evidence via [the existing view](../../packages/maxitor/maxitor-core/schema/plugins/installing_approvals_view.py).

**Alternatives.** Reusing journal consent would introduce an unrelated grant. An offline process, a failed authority lookup or a withdrawn catalog listing cannot establish revocation. No user command may bypass a blocked planned change by labeling it a revocation.

## 6. What constitutes evidence?

**Decision.** Compare a populated upgrade and an empty installation, the packaged optional variant and unchanged required fixture, two organizations and both installation orders. Drive real Settings → Plugins for browser acceptance. Preserve #95's measured intake checks.

**Evidence.** [Migration verification](../../packages/maxitor/maxitor-core/maxitor/core/extensions/migrate.py) checks earlier SQL digests. The [snapshot builder](../../packages/maxitor-extension-events/schema/build.py) currently regenerates historical files from table definitions. A changed live snapshot must leave the locked historical bytes intact. The [observer](../../packages/maxitor/maxitor-core/tests/events_host/fixtures/notes_observer/maxitor-plugin.yaml) is a format 5 test declaration. The [host browser fixture](../../packages/maxitor/maxitor-core/tests/events_host/browser.py) substitutes part of the application boundary. The [regular stand](../../scripts/core_stand_events.py) offers Notes up front.

**Alternatives.** Editing the required fixture removes the comparison. Editing a published Notes wheel in place invalidates release evidence. A mock-only browser test cannot demonstrate signed preview, installation and durable recovery. Stage catalog publication on an isolated stand and use distinct immutable test releases for contract changes.
