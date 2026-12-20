# Feature Specification · Event subscriptions to optional plugins

**Feature Branch** `feature/issue-143-optional-event-subscriptions`

**Created** 2026-12-18

**Status** Draft

**Input** [Issue #143](https://github.com/bystrovmaxim/gnomon/issues/143) · Step 14.2 of [Maxitor plugins](https://github.com/bystrovmaxim/gnomon/issues/72)

A **subscriber** is a plugin that reacts to events. A team can install it before the plugin that publishes those events. That plugin is the **provider**. Once both are enabled and compatible in the same organization, the subscriber can react to the public events its administrator reviewed. If the connection ends, the subscriber keeps its own features, saved work and unrelated subscriptions.

For example, a team installs an observer before installing Notes. The observer counts item renames from the moment the connection starts. Turning Notes off leaves the count intact. Turning it back on starts a fresh period. The same applies if Notes keeps running while the observer withdraws its rule. Renames written during the gap never enter the count. Notes and the observer are test examples. The same rules apply to any eligible pair.

## Clarifications

### Session 2026-12-18

- Q: What happens when an administrator tries to disable a provider while an optional subscriber still has unconfirmed events from it? → A: Block the request and show the affected count. Keep the provider active. After resolution the administrator must request and confirm the change again. Never disable it automatically.
- Q: What happens to unresolved deliveries when permission to receive them has already been revoked? → A: Automatically close only the affected positions with the reason “Access revoked”. Show the administrator the count and reason. Continue authorized work in order without waiting for confirmation. Restoring access never reopens those positions.
- Q: May a subscriber be installed when the optional provider is missing even from the marketplace catalog? → A: Yes. Validate the subscriber's declaration immediately. Defer checks that need the provider's public contract until connection. Keep an incompatible subscription inactive and show the administrator why.
- Q: What if the same optional provider supports only one of two separate subscriptions? → A: Activate the compatible subscription and show why the other is inactive. A later compatible provider release can activate the second without reinstalling the subscriber or interrupting the first.
- Q: What if one subscription explicitly lists several events and the provider supports only some of them? → A: Keep the whole subscription inactive until all named events are compatible. Authors who want independent activation declare separate subscriptions.

### Review decisions 2026-12-20

- **Participants.** Each eligibility period has exactly one subscriber installation and one distinct provider installation in the same organization. Both links are mandatory. An installation has zero or more periods in either role. The [model](data-model.md#registry-intervals) records both directions under rules 7 and 23.
- **Authority.** Only the core can confirm loss of a specific permission. A later verified grant starts a new period. Neither a restart nor a successful lookup restores a revoked grant.
- **Changing dependency kind.** Moving between required and optional changes the basis of delivery in either direction. Resolve affected work under its original permission before a switch that would remove it.
- **Competing closures.** The first applicable committed decision determines the reason for each position. Recovery must preserve that order even if notifications arrive in reverse.
- **Evidence.** Use two test variants for independent installation and mixed queues. Keep the core marketplace journey separate from the browser checks on a pushed commit. Match the focused commands to the tasks in each phase.

## User Scenarios & Testing

### User Story 1 — Use a subscriber with or without its provider (P1)

As an organization administrator, I want to see which events a plugin could receive and install it even if we have yet to choose the optional provider.

**Why this priority** A team can adopt the subscriber on its own and understand the access that a later installation would activate.

**Independent Test** Use the standalone variant of the [packaged observer](quickstart.md#packaged-proof). Install the observer first in one organization and Notes first in another. Compare the marketplace preview, actual availability and saved results after adding and renaming an item.

**Acceptance Scenarios**

1. **Given** event delivery is available and the catalog contains no Notes release, **When** the administrator installs a valid observer, **Then** its independent features work, Notes stays absent and the subscription shows that its source contract has yet to be checked. Adding Notes to the catalog alone grants no access.
2. **Given** either plugin is active alone, **When** the administrator reviews and completes the second compatible activation, **Then** the preview identifies the new event access and the first matching change produces exactly one result in that organization.
3. **Given** two separate subscriptions to one optional provider, **When** its selected release supports only the first, **Then** the first activates and the second stays inactive with a specific reason visible to the administrator. Compatible pages and ordinary plugin calls still work. If the release is outside the declared dependency range, both subscriptions stay inactive. Neither plugin loses its independent features.
4. **Given** Notes sends an item rename and records a separate change outside its public offers, **When** the ordinary subscription selects only renames, **Then** the observer receives only the rename with its permitted fields. A consumer declaring only the optional dependency receives neither change. A separately approved Event Log follows its own grant.
5. **Given** one subscription explicitly requests both creation and cancellation, **When** the selected provider offers only creation, **Then** neither event is delivered through this rule. The administrator sees that cancellation is missing. Once both are compatible and approved, both qualify from the same activation time. Earlier creations are never backfilled.

### User Story 2 — Keep the right events across a disconnection (P1)

As a subscriber owner, I want a count I can trust when a sender retries an event or submits it late.

**Why this priority** The administrator's decision to connect two plugins has a time boundary. A delayed submission must respect it.

**Independent Test** Use controlled writing times and distinct event identities. Keep the writer active while withdrawing and later restoring the subscriber's rule so events can legitimately be written during the gap.

**Acceptance Scenarios**

1. **Given** a subscription starts at 10:00, **When** a previously unseen event written just before 10:00 and another written at 10:00 arrive afterwards, **Then** only the second qualifies.
2. **Given** the rule ends at 10:10 and returns at 10:20, **When** an event written at 10:15 first arrives after 10:20, **Then** it creates zero copies for this subscription. A fresh matching event written at 10:20 creates one.
3. **Given** a decision already accepted with one recipient or none, **When** the same authorized sender repeats the same event after a connection change or a restart, **Then** the original decision stands. No new recipient, position or saved effect appears.
4. **Given** the first subscription is active and the second is incompatible, **When** a reviewed provider upgrade makes both compatible, **Then** the second activates without reinstalling the subscriber. Its newly covered matches start at activation. The first retains its start and pending positions. An eligible event for the first written before the upgrade and submitted afterwards still produces exactly one copy.
5. **Given** intake and a change to the same connection overlap, **When** both finish, **Then** the decision reflects one complete ordering of those operations. Every accepted copy is accounted for under that ordering.

### User Story 3 — Change a connection without losing pending work (P1)

As an administrator, I want to know what would happen to accepted events before disabling a provider or changing either release.

**Why this priority** An accepted event may already have changed the subscriber's data when a reply goes missing. The administrator needs a safe way to finish the change.

**Independent Test** Use the mixed variant. Place an optional event between a core event and an event from a required provider in one subscriber's queue. Interrupt the reply after the optional effect is saved. Review a proposed disconnection, restart delivery, finish recovery and compare the original positions with the saved results.

**Acceptance Scenarios**

1. **Given** two queued events from Notes and a third awaiting acknowledgement, **When** the administrator tries to disable Notes while the observer stays enabled, **Then** Maxitor blocks the request, shows three affected positions, names the source and subscriber and explains the reason and recovery choices. Notes stays enabled and the observer keeps receiving matching events.
2. **Given** the original access still holds, **When** delivery retries the interrupted position, **Then** the subscriber recognizes its saved result, the next position follows in order and Notes stays enabled even after all three positions are resolved. Disabling Notes requires a fresh request and confirmation. A new unresolved delivery blocks the new request again.
3. **Given** a pending event a replacement cannot consume, **When** an incompatible switch is requested, **Then** Maxitor refuses the switch until processing or permitted explicit resolution completes. A compatible repair can proceed with the same outstanding work. Cancelling or failing the switch preserves the previous selection.
4. **Given** a failing first unresolved position, **When** an authorized administrator confirms a skip for that exact event and position, **Then** further attempts stop, one decision is recorded and the next position can proceed. An earlier attempt may still finish. Its late reply cannot alter the decision or advance another position.
5. **Given** three unresolved optional events followed by two core events, **When** the subscriber loses permission for the three optional events, **Then** Maxitor automatically closes those three positions, shows the administrator a count of three and the reason “Access revoked”, and delivers the two core events in order without waiting for confirmation. Restart, a late reply and restored access cannot reopen the three positions.
6. **Given** a core event at position 41, an optional event at 42 and a required event at 43, **When** the optional permission ends immediately, **Then** position 42 closes automatically with the reason “Access revoked” even if never attempted. Position 43 still waits for 41 and proceeds once 41 resolves. If the subscriber itself is disabled instead, all three pending positions close and none can reappear after re-enablement.
7. **Given** a pending position from a provider and a proposed change from required to optional or the reverse, **When** the new release would replace the position's original permission, **Then** the preview counts the position once and the switch is blocked even for an identical receiver. After resolution and fresh review, the new permission covers only new eligible writes. Repeat in both directions with an unrelated position still pending.
8. **Given** positions 41–43 from scenario 6, **When** the core commits revocation for 42, delivery reconciliation is interrupted and the subscriber is disabled, **Then** 42 keeps “Access revoked” and 41 and 43 close with the subscriber period. Reversing the commits gives three whole-period closures. Restart and duplicate notices change neither result.
9. **Given** a revoked period and two otherwise compatible active plugins, **When** the system restarts, checks access again or receives a stale grant, **Then** delivery stays closed. Only a new core-confirmed grant for the exact scope can restore it. A write from the gap produces zero copies, a write at the new start produces one and a late notice for the old period changes nothing.

### User Story 4 — Review a release and recover service (P2)

As a plugin author, I want the author check and the marketplace to agree about valid subscriptions. As an operator, I want to distinguish a temporary failure from a lost permission.

**Why this priority** Authors can correct ambiguous declarations before release. Operators can repair an outage without discarding work.

**Independent Test** Check the same valid and invalid releases as an author and through the marketplace. Stop the receiving process with both plugins enabled, inspect the blocked queue in plugin details and restore the process.

**Acceptance Scenarios**

1. **Given** overlapping rules that select the same event, **When** both select the same action, **Then** one copy is delivered. If they select different actions, both checks refuse the release and identify the conflict.
2. **Given** no optional provider in the catalog, **When** the author and marketplace check a subscriber with an undeclared or indirect source, a malformed filter or a missing receiver, **Then** both reject the defective release and preserve the working one. For a valid declaration both report the pending contract check. With the same provider contract both identify the same invalid event combination or incompatible input field.
3. **Given** a temporary process failure with unchanged permissions, **When** service resumes, **Then** the first unresolved position is retried under the existing policy. Its original period is preserved. A different subscriber and a second organization can each progress throughout the outage.
4. **Given** a read-only tab, a different organization, a member without administrative rights or an outdated confirmation, **When** someone attempts to resolve the position, **Then** the queue stays unchanged and the caller learns no private event content.

### Edge Cases

- An application can be the provider for one connection and the subscriber for another. Evaluate each direction separately. Keep the existing restrictions on cycles.
- Removing one of two matching rules leaves access continuous for matches still covered by the same approved action. Removing the last matching rule ends that coverage.
- A change can affect positions behind an unrelated blocked head. Show those positions in the count. The administrator cannot skip ahead to reach them.
- A timeout leaves the outcome uncertain. A saved effect and a missing reply can coexist. A second installation or a later grant cannot claim the old work.
- An unavailable authority prevents a fresh delivery until its decision is known. Only a confirmed end of authorization closes a period. An outage, a timeout or an unavailable decision alone never justifies closing a position.

## Requirements

### Functional Requirements

#### Reviewed access

- **FR-001** A plugin author MUST be able to declare a subscription to an explicitly named direct optional provider in the release passport. The release's reviewed declaration is the upper bound. An optional dependency alone grants no events. A subscriber requiring delivery still requires the events extension. With other prerequisites satisfied, installation and independent use MUST succeed even if the catalog contains no release of the optional provider. No provider is installed or enabled on the subscriber's behalf.
- **FR-002** Author and marketplace checks MUST agree for the same inputs. Validate the direct dependency identity, version range, filter syntax, receiver path, input declaration, delivery role and conflicts immediately. Reject undeclared or indirect sources and locally invalid declarations even with no catalog entry.
  - **Missing provider.** When the optional provider is absent from the catalog, defer only checks requiring its public contract. Report the subscription as inactive pending verification. Listing a release alone MUST NOT activate it.
  - **Connection.** Before granting access, check the selected provider's identity, release range and direct connection under FR-005. If these shared prerequisites fail, all subscriptions through that connection stay inactive. Apply FR-010 before changing an existing connection.
  - **Separate subscriptions.** For each valid subscription independently, check public event names, channels, levels, valid combinations and receiver field compatibility against the selected contract. Activate each authorized compatible subscription even if another to the same provider is incompatible. Recheck on a provider release change without requiring subscriber reinstallation. Preserve continuous coverage under FR-006 and enforce the overlap rules in FR-003.
- **FR-003** Event name, channel and level MUST match the same public offer. Each filter contains an explicit list or a wildcard. Omitting a filter grants no access. Preserve [the existing named and wildcard input rules](../091-plugin-events/spec.md#recording-and-routing). Check explicitly selected values against the public contract under FR-002. Within one subscription all explicitly named events MUST be compatible before any can activate. An unsupported name or incompatible input keeps that entire rule inactive. Never silently narrow the list. A wildcard can include future public matches within the reviewed scope and does not require a list of future event names. Overlap at the same action MUST produce one copy regardless of rule order. Reject overlap at different actions before activation.
- **FR-004** For each subscription the organization administrator MUST see its status, any reason for inactivity, source, recipient, selected events, channels and levels, wildcard scope, current matches and additions or losses before confirmation. Distinguish a missing catalog entry with verification pending, a listed but uninstalled provider, disablement, incompatibility, missing approval and temporary failure. Recheck the reviewed change when it takes effect. Changed access or affected work MUST invalidate a stale confirmation. Preserve the working selection on refusal, cancellation or failed activation.

#### Eligibility and order

- **FR-005** Delivery MUST require both active releases, a current direct connection under [#142](../093-optional-plugin-dependencies/spec.md), a compatible public offer, the reviewed matching rule and any applicable approvals in the same organization. Assess event compatibility separately from page attachment. Ordinary delivery MUST expose only permitted fields and delivery metadata. It MUST grant no additional right to query the provider or the organization journal.
  - **Authority for an existing grant.** The core's trusted lifecycle decision identifies the organization, both installations and the exact affected periods. A plugin, a public command or a failed check cannot assert revocation. A confirmed loss remains effective across selection recalculation until the core verifies a fresh grant for that scope and the current reviewed releases. Repeating a decision is harmless. This adds no approval screen.
- **FR-006** Determine continuous eligibility for each organization, subscriber, provider and covered match. Start at the last instant all conditions became true and include that instant. Require both current eligibility at authoritative intake and an original writing time within that period. An uninterrupted compatible switch preserves the start. A gap resets it only for the affected coverage. Reconnection MUST NOT fetch or deliver events written before the new start.
- **FR-007** The core and the events extension MUST order intake and changes to a connection consistently within the organization. Acceptance records one durable decision and all selected copies together, including an empty selection. A verified replay of the same accepted identity and event MUST return the original decision even after a restart, a grant change or cleanup of resolved positions. Conflicting reuse of an identity MUST NOT change it. Preserve existing authentication and writer checks.
- **FR-008** Preserve one ordered queue for each subscriber and organization across sources, receivers, releases and connection changes. Keep the writer's order within a sending process and acceptance order across processes. Preserve identity, original input, time and position on retries. Only the first unresolved position can be attempted. A stalled subscriber MUST NOT stop another subscriber or another organization.
- **FR-009** Every attempt MUST verify that delivery remains authorized for its original period. Keep [#95's recovery and receipt guarantees](../091-plugin-events/spec.md#delivery-and-recovery). A subscriber using Maxitor's transactional storage saves a receipt together with its effect. Loss of acknowledgement, overlapping attempts, a compatible repair or restart MUST yield one committed effect. Preserve the acknowledged boundary and outstanding receipts through handover. Subscribers without transactional storage remain responsible for handling repeats.

#### Changing the connection

- **FR-010** Before a planned change to either side, identify affected queued and in-flight positions by organization, source and subscriber. Count each position once, including those behind an unrelated head. Check the original input against the candidate's authorized receivers. A compatible repair MUST preserve pending work. Preserve the existing writer handover rules independently.
  - **Blocked change.** If a planned change would leave any unresolved position without an authorized compatible receiver while the subscriber stays enabled, Maxitor MUST block the request and show the count and reason. Keep current releases, permissions, matching and delivery active. Resolving the last position or restarting MUST NOT apply the change. The administrator MUST request and confirm it again. Recheck all affected positions at the switch, including new arrivals. Only a zero affected count permits the change to proceed.
  - **Required ↔ optional.** Check both directions as planned changes. An identical receiver or payload alone cannot transfer authority. Count only positions whose original authorization or compatible receiver would be lost. A change of kind replaces the old authorization for that source. Never retag an accepted position. Apply all ordinary required-dependency checks when entering required mode. A successful switch starts the new basis at the switch instant or later when eligible. Preserve unrelated periods, the queue and prior decisions.
- **FR-011** When a link ends, stop allocating new copies through that link. Never initiate another attempt after its authorization ends. Keep every earlier position accounted for, including uncertain attempts. Preserve unrelated positions, their order and all saved effects. Closing a single link MUST NOT close the subscriber's entire delivery period. Disabling or removing the subscriber retains the existing whole-period rules of [#95](../091-plugin-events/spec.md#delivery-and-recovery).
  - **Revoked access.** Once revocation is confirmed while the subscriber remains enabled, Maxitor MUST automatically close each affected unresolved position exactly once with the reason “Access revoked”. Include unattempted positions, positions behind an unrelated head and calls awaiting a reply. A call already dispatched may finish. Preserve its saved effect and disregard any late reply. Continue authorized work in order without administrator confirmation. Neither restart nor a new grant may reopen or retry a closed position.
  - **Competing endings.** For each unresolved position the first applicable decision committed by the core wins. An earlier selective revocation keeps its reason even if a later subscriber disablement reaches delivery first. A prior whole-period end leaves nothing for a later selective revocation. Preserve already delivered and manually skipped outcomes.
- **FR-012** Only an administrator of the affected organization in a writable tab may confirm [Skip further delivery attempts](../091-plugin-events/contracts/operations.md#intervention) for the exact failing head after an attempted delivery. Require the same subscriber, position and event identity at confirmation. Explain that an earlier attempt may finish and saved work remains. Allow cancellation. Record the decision once, reject stale targets, and ignore late replies for resolved positions. No bulk or automatic skip is permitted. Record closure due to revocation separately from an administrator's skip.
- **FR-013** The administrator MUST be able to inspect the affected sources, counts, current head, oldest pending age, safe reason, attempts and recovery choices in the existing plugin details and change review. Distinguish waiting, an uncertain reply, a failed delivery, successful delivery, an explicit skip and an ended authorization. For revoked access show the affected count and reason without claiming that an unconfirmed call had no effect. Preserve evidence through restart under the existing retention rules. Exclude payloads and credentials from diagnostics. Keep organization and operator permissions separate.
- **FR-014** Core subscriptions, required provider subscriptions and separately approved Event Log coverage MUST continue to use their own eligibility decisions. Adding or withdrawing an optional rule MUST NOT change those grants, duplicate journal rows or alter prior results. The required and optional declarations for the same provider remain mutually exclusive. An optional rule cannot make a private event public.

#### Transition decisions

The table applies FR-002 through FR-014. The first column describes a requested or observed change. A requested change takes effect only after its checks succeed. An **affected position** is an accepted copy whose original permission or receiver would cease to work. **In flight** means a call has begun and its outcome is still unknown. All decisions survive restart.

| Change | Eligibility for new copies | Queued and in-flight work, authorization and order | Operator action and recovery after restart |
| --- | --- | --- | --- |
| Optional provider missing from the catalog | Install a valid subscriber with the subscription inactive. | No copies or backlog for this subscription. | Show verification pending. Check the selected contract before connecting. |
| Provider listed but uninstalled, disabled or outside the dependency requirements at initial connection | All subscriptions through the connection are inactive. | No positions for this link. Other sources keep their order. | Show why it is inactive. Recheck on a relevant change. |
| Only some separate subscriptions to an eligible provider match its contract | Activate each compatible, approved subscription. | Preserve existing positions and start times for continuous matches. A newly compatible rule creates no backlog or duplicate copies. | Show each result and the reason for each mismatch. Recheck at a provider upgrade under the same review and pending work rules. |
| One subscription explicitly lists several events and a required event is missing or incompatible | The whole rule is inactive. Evaluate separate rules independently. | No copies through the incomplete rule. FR-010 applies before a planned loss of coverage. | Identify the missing or incompatible event. Start all newly covered matches together once the entire rule qualifies. |
| First compatible activation or return after a gap | Start a new inclusive period for newly covered matches. | No redelivery from a closed period. Retain earlier results and the queue's sequence. | Show the start. Reuse it after restart. |
| Temporary process outage or uncertain access check | An outage leaves the period intact. Defer decisions requiring an unavailable authority. | Keep the head and retry under the existing policy. Do not dispatch without verified permission. | Show the failure and resume from the same position on recovery. |
| Compatible release change or repair on either side | Preserve uninterrupted matches. | Preserve pending positions and receipts. Coordinate outstanding attempts under the existing safe handover. | Allow the repair. On failure restore the prior selection and resume its work. |
| Planned provider disablement or removal, incompatible switch, rule withdrawal or narrowing while the subscriber stays enabled | Keep the current selection and accept new matches while blocked. End only the lost coverage at a successful switch. | Process in order under valid access. Count queued and unconfirmed positions. Permit repair or an explicit skip under FR-012. | Block and explain the affected count. Require a fresh administrator request, recheck and confirmation. Neither restart nor an empty queue triggers a switch. |
| Required becomes optional or optional becomes required | Verify the new dependency and start its coverage only after approval and successful selection. | Block while positions would lose their original permission. Never move them between grants. | Show the direction and affected count. Recheck on fresh confirmation. |
| Access already revoked while the subscriber stays enabled | Stop immediately for the lost coverage. | Automatically close only affected unresolved positions with the reason “Access revoked”. An earlier call may finish. Preserve its effect and disregard a late reply. | Show the count and reason. Continue authorized work in order without confirmation, including after restart. Restoring access never reopens closed positions. |
| Subscriber disabled or removed | End the entire subscriber period in that organization. | Close all remaining positions for that period under #95. End retries. Retain completed effects and disregard late replies. | Report the closure. Re-enabling starts a new period, even after restart. |
| Revocation and subscriber disablement overlap | Both prevent dispatch through ended permissions. | Apply the first committed reason per position, regardless of notification order. | Show disjoint counts after recovery and keep the original effects. |

#### Proof and documentation

- **FR-015** Prove these outcomes using two variants of one packaged test observer and the existing Notes public events on an isolated local stand. Keep the [required observer](../../packages/maxitor/maxitor-core/tests/events_host/fixtures/notes_observer/maxitor-plugin.yaml) as a comparison. The standalone variant must work with no optional source in the catalog. The mixed variant must consume core, optional and required events in one queue. Include a second organization, an independent subscriber, a required source, a core event and a separately approved journal. Verify marketplace review and recovery in a separate live browser journey on the isolated stand. Record this result separately from the pushed-commit browser status. Use the same product rules for every plugin identity.
- **FR-016** The [events guides](../../docs/extensions/events/index.md), [operating instructions](../../docs/extensions/events/operations.md), [plugin tutorial](../../docs/plugins/tutorial/index.md), [Core API](../../docs/plugins/core-api.md) and [responsibilities](../../docs/plugins/responsibilities.md) MUST explain declaration, review, activation, gaps, retries, recovery, permissions and migration from the existing restriction. Include a reproducible example showing how an author verifies the absence of access, a connection and a later disconnection. Contrast one explicit event list with two independently activated subscriptions.

### Implementation constraints

- Reads changed for this feature MUST return full or partially loaded model entities and typed links. The owning resource assembles them. Nested calls use its dedicated wrapper on the same connection. Only the owner controls transactions. Verify this for the registry and private event store.
- Shared admission and pending-work decisions MUST be typed AOA actions called through declared dependencies and `box`. Each caller's own steps belong directly in its aspects. Verify the [action and resource boundaries](data-model.md#aoa-and-privileges) without changing unrelated APIs.
- The [focused checks](quickstart.md#focused-checks) MUST cover every test file assigned to phases 1–3 in [the tasks](tasks.md), with each case assigned once. The marketplace journey has its own evidence.

### Key Entities

- **Subscription** — a reviewed rule belonging to one subscriber release and naming one direct source, public event filters and one receiving action. A release can declare zero or more subscriptions per optional provider. Each has one compatibility result for its entire explicit event list. They share the subscriber's queue within an organization.
- **Eligibility period** — the uninterrupted interval during which a particular match is authorized for a provider and subscriber in one organization. Several such periods can start and end during one subscriber enablement. Its subscriber and provider roles refer to installations of different plugins within the same organization.
- **Submission** — the permanent acceptance decision for an event identity, including a decision with no matching recipients.
- **Queue and delivery** — the ordered work of one subscriber in one organization and the position of one accepted copy within it. A resolution explains why no further attempt is due.
- **Receipt** — the subscriber's evidence that an effect was saved for a particular event and position. The acknowledged mark preserves protection against repeats after a receipt is retired.

### Data ownership and access

Keep [the existing PostgreSQL ownership and privilege boundaries](../091-plugin-events/spec.md#data-ownership-and-access) and the single delivery queue per subscriber and organization. This feature grants no additional cross-schema access.

| Schema | Owner, purpose and permitted operations |
| --- | --- |
| `platform` and `organization` | `maxitor_core` maintains extension status, service identities, organizations and membership. Existing scoped checks determine availability and administrator authority. |
| `plugins` | `maxitor_core` controls selected releases, permissions and organization connections. `maxitor_installer` registers declarations and performs authorized installation transitions. Only the core controls journal grants. |
| `ext_events` | `maxitor_installer` owns the private schema and migration ledger. The `ext_events` role owns the delivery data and maintains acceptance decisions, positions, retries and resolutions. Plugins cannot inspect it. |
| Each plugin version's schema | `maxitor_installer` provisions the schema and performs verified handovers. Each plugin role reads and writes only its own authorized data, effects and receipts. The extension and other plugins receive no direct access. |

## Success Criteria

### Measurable Outcomes

- **SC-001** In two organizations, both installation orders succeed with zero forced provider installations. In the subscriber-first case start with no provider in the catalog. For two separate subscriptions to distinct events from one provider, verify zero copies before connection. With only the first compatible, verify one active subscription, one visible incompatibility and one copy of the first matching event. Repeat with a single rule listing both events. The same provider yields zero active rules and zero copies through that rule. Once both events are supported, verify one active rule, one copy per new matching event and zero historical copies. Observed access agrees with the transition table and marketplace preview.
- **SC-002** With activation at 10:00, withdrawal at 10:10 and restoration at 10:20, distinct events written just before 10:00, at 10:00, at 10:15 and at 10:20 produce respectively **0, 1, 0 and 1** optional copies. Submit the gap event late. Repeating every accepted identity after reconnection adds zero copies, including for original zero-recipient decisions. In Story 2.4 the same subscriber installation shows two active subscriptions after the upgrade. A new event for each yields one copy each. The first retains its original pending positions without duplicates.
- **SC-003** For each transition with a mixed queue, compare the original ordered positions with the final account. Each position appears exactly once as pending, delivered, explicitly skipped or closed with a reason. No later position overtakes an unresolved one. Both the second organization and an independent subscriber complete a new eligible delivery while the first queue is blocked. In Story 3.8 compare one revocation plus two whole-period closures with zero revocations plus three whole-period closures. Both orders leave zero unresolved positions and zero skips.
- **SC-004** Interrupt the reply after the observer saves the 10:00 event, restart and finish recovery. The stored count increases by exactly one for that event. Compatible repair, a duplicate attempt and a late reply produce zero additional effects. A refused switch leaves all selected versions and pending positions intact. With two queued positions and one in flight, the count is three. After resolution and restart the provider stays enabled. One new pending position blocks a second request with a count of one. A fresh confirmed request succeeds once the count reaches zero and the other checks pass. For each direction in Story 3.7, one affected position blocks the change. Once only unrelated work remains, a fresh review reports zero affected positions and the switch preserves that work.
- **SC-005** Run both orderings of a competing acceptance and disconnection. Every outcome matches one authorized ordering, with zero attempts begun after revocation and zero deliveries from a closed period under a new permission. With three affected positions followed by two authorized core events, observe exactly three “Access revoked” closures, zero skips and two ordered core deliveries without administrator action. Repeat with a restart, an outstanding reply and a new grant. The same three positions stay closed. Changing the optional link alone changes no required, core or journal recipient decision. In Story 3.9 a stale grant opens zero periods. A fresh grant opens exactly one new period for the tested match.
- **SC-006** Every valid and invalid example in Story 4 yields the same author and marketplace verdict. Every stale, read-only or unauthorized intervention leaves the queue unchanged. A confirmed valid skip resolves one position and records one decision. No diagnostic exposes event contents.
- **SC-007** Following the published instructions on a clean stand, a reviewer can reproduce both connection states, identify the exact blocked source and affected count, complete recovery and verify the saved result without inspecting private storage. An upgraded stand preserves pre-existing required and journal deliveries in their original order. The upgraded stand and the clean stand give the same decisions for new events.

## Assumptions

- [#95](../091-plugin-events/spec.md) defines acceptance, ordered delivery, recovery and journal access. For optional sources only, FR-002 here replaces [#95's requirement for a known writer in the catalog](../091-plugin-events/contracts/declarations.md) with verification before connection. Core and required sources retain their existing checks. The guarantee begins at durable acceptance. A writer's business change can still precede it. This work adds no sender queue, polling for missed events or replay of history.
- [#142](../093-optional-plugin-dependencies/spec.md) supplies the direct optional connection. This feature replaces its FR-013 prohibition only for separately declared and reviewed subscriptions. Existing releases gain no automatic subscriptions. A release change is required to edit a rule.
- The optional observer has two test variants. The existing required observer remains a control. It uses the current marketplace, plugin details and recovery controls. Product-specific handling for Notes, a new journal, a global delivery panel, changes to Dashboard and a production rollout are outside scope.
- [#94](https://github.com/bystrovmaxim/gnomon/issues/94) owns physical plugin removal. This specification defines the delivery obligations at that boundary. Protected references and opening a container graph are separate work.

The [clarifications](#clarifications) and the [review decisions](#review-decisions-2026-12-20) govern this scope. FR-010 covers planned changes. FR-011 covers access already revoked.
