# Feature Specification · Protected references between Maxitor plugins

**Feature Branch** `feature/issue-140-protected-plugin-references`

**Created** 2026-12-20

**Status** Draft

**Input** [Issue #140](https://github.com/bystrovmaxim/gnomon/issues/140) · Step 14.3 of [Maxitor plugins](https://github.com/bystrovmaxim/gnomon/issues/72)

A project brief and a task both link to the same published note. If someone deletes the note, both teams lose part of their work. A **protected reference** lets the owner of the note refuse that deletion until the last link is released.

The **owner** is the plugin responsible for the object being linked to. A **consumer** is a plugin that uses it. Here Notes owns note 7. Tasks and Projects are example consumers. The same rules apply to any participating plugins within one organization.

| Action | What protects note 7 | Can a member with deletion rights remove it? |
| --- | --- | --- |
| Attach it to task 42 and use it as the brief for project 15 | Two independent links | No |
| Remove the task attachment | The project brief | No |
| Disable Projects | The project brief still exists | No |
| Enable Projects and remove its brief | Nothing, once the owner confirms release | Yes, on a new deletion request |

## Clarifications

### Session 2026-12-20

The maintainer chose the first answer and delegated the other four decisions for this specification. Interface approval remains with the maintainer.

- Q: Can a consumer protect an object through an optional dependency? → A: Yes. Both required and optional direct dependencies qualify. A new link needs an explicit declaration for that target type and an active, authorized connection. Disconnecting either participant preserves existing protections.
- Q: What does a protected link to a note follow across edits and rollbacks? → A: It follows the current published note. A private draft may mark it for deletion. Refuse the entire publication or rollback if the resulting revision would remove it. Keep the draft and all existing links.
- Q: What happens when two editors replace the same attachment at the same time? → A: Each slot has at most one saved link. The first change saved against the expected slot version wins. The other editor sees a conflict. Different slots can independently protect the same object.
- Q: What can a member change when the owner cannot be reached? → A: Do not queue a new attachment or replacement for later. Keep the member's edits and the previous link. If a save may already have succeeded, report it as pending until verified. Authorized local removal can proceed while the owner's protection stays in place.
- Q: Who can release an abandoned reservation and what evidence is enough? → A: An operator authorized for that organization may repair one reservation after the consumer proves that the exact attempted save was cancelled and cannot complete. No role can override a live link, missing proof or a changed attachment.

## User Scenarios & Testing *(mandatory)*

### User Story 1 — Keep a linked object available (P1)

As an editor, I want to know why a change would break someone else's work and keep my edits when that change is refused.

**Why this priority** A single unguarded deletion can break every existing link.

**Independent Test** In one organization, publish note 7 and use it from two independent test plugins. Repeat the deletion after removing each link. Inspect the published revision and the editor's draft after each refusal.

**Acceptance Scenarios**

1. **Given** both links in the example, **when** an editor marks note 7 for deletion in a private draft and tries to publish it alongside another change, **then** Notes refuses the whole publication, retains the draft and leaves both links and the published revision intact.
2. **Given** a protected note, **when** someone restores a revision that omits it, **then** the restoration is refused. A revision that changes only the text can still be published. From Now, both links open that exact published note with its updated text for an authorized reader.
3. **Given** two references, **when** the task attachment is removed, **then** the project still blocks deletion. Once both links have been released, nothing is deleted automatically. A fresh authorized request can remove the note.
4. **Given** an editor who can delete the note but cannot see the project, **when** the project blocks deletion, **then** the editor learns that the note is in use without learning the project's identity or contents. A separate request for details can show the readable task only.

### User Story 2 — Connect another plugin without changing the owner (P1)

As a plugin author, I want to declare which public objects I can link to and use the shared protection mechanism when my plugin is installed.

**Why this priority** An organization must be able to add a consumer without coordinating a new release of every owner.

**Independent Test** Start with Notes already serving the first two consumers. Install a third independently packaged consumer. Compare the owner before and after, then link and unlink the note through that consumer.

**Acceptance Scenarios**

1. **Given** a compatible, authorized third consumer, **when** it links a calendar entry to note 7, **then** that link protects the note without any owner code, storage structure, release or configuration change.
2. **Given** a plugin with only an ordinary dependency, **when** it tries to protect a note or release somebody else's link, **then** neither attempt changes protection. Existing ordinary integrations keep their behavior.
3. **Given** two organizations using identical object numbers, **when** a member of one tries to name the other organization or claim another consumer's identity, **then** neither organization's records change and the reply discloses no foreign object.
4. **Given** two attachments on one task pointing to the same note, **when** one is removed, **then** the other continues to protect it. Deleting the task removes its remaining links only after the task deletion succeeds.
5. **Given** valid and invalid consumer declarations and the same owner release, **when** an author checks them and an administrator tries to install or upgrade them, **then** each review identifies the same unsupported targets or incompatible versions. An invalid declaration cannot replace a working installation.

### User Story 3 — Save, replace and recover links safely (P1)

As a member, I want a successful save to leave a usable link, even if someone attempts deletion at the same time or a plugin restarts during the save.

**Why this priority** A lost reply can make a completed operation appear to have failed.

**Independent Test** Race an attachment against deletion in both orders. Interrupt each side of a save, replacement and removal, restart the participants and retry with event delivery stopped.

**Acceptance Scenarios**

1. **Given** an unprotected note, **when** attaching and deleting it compete, **then** either protection wins and deletion is refused, or deletion wins and no link to the deleted note can become visible.
2. **Given** an owner that has accepted a reservation, **when** the consumer saves its link but the confirmation reply is lost, **then** deletion stays blocked. Recovery leaves exactly one link and one matching protection.
3. **Given** a task pointing to note 7, **when** a replacement with note 8 fails before the task changes, **then** note 7 stays linked and protected. After a successful switch, note 8 is protected before note 7 can be released. If a later change removes the link to 8 before confirmation arrives, the verified removal must still allow 7 to be released.
4. **Given** a link was removed and reattached, **when** a delayed release for the old attachment arrives, **then** the new one survives. An old request cannot attach to a different note that reused the same number.

### User Story 4 — Keep protection during maintenance and outages (P2)

As an administrator or operator, I want to distinguish a live reference from an interrupted operation and resolve it without destroying data.

**Why this priority** An outage must never count as permission to release someone else's link.

**Independent Test** Disable each participant in turn, switch compatible versions, restore a saved state and recover an abandoned reservation. Compare results with a second unaffected organization.

**Acceptance Scenarios**

1. **Given** a saved link and an unfinished reservation, **when** a participant stops, is disabled or loses access, **then** both protections survive. A compatible restart or upgrade preserves their identities. While an optional connection is inactive, the consumer can continue unrelated work but cannot create a new link.
2. **Given** a change that would discard a protected object or the evidence needed to release it, **when** an administrator requests that change, **then** the change is refused before data is lost. Other organizations remain unaffected.
3. **Given** an uncertain save, **when** an operator investigates, **then** the operator can distinguish an unanswered operation from a proven cancellation. A missing record or an operator's assertion cannot justify release. A verified repair frees only the abandoned reservation. Both accepted and refused attempts record who did what and why.
4. **Given** an unavailable owner, **when** a member tries to add or replace a link, **then** a definite failure preserves the edits and any prior link. Reconnection alone cannot apply that failed change. If the save outcome is unknown, the member sees a pending result until recovery establishes it. Unrelated work, including links owned by another healthy plugin, continues.

### Edge Cases

| Situation | Required outcome |
| --- | --- |
| An editor marks a published note for deletion in a private draft or discards that change | Both actions work. Other members and consumers still see the published note. |
| A consumer selects an unpublished note or a specific historical copy | Reject the attachment without creating a reservation. |
| A link is created after the editor prepared the deletion | Publication rechecks protection, including any conflict resolution that chooses overwrite. |
| A protected object would disappear through bulk removal, archiving or removal of its parent | The same protection applies wherever the operation makes the object unavailable. |
| Two editors replace or clear the same slot from the same version | Only one change takes effect. The other editor must review the current value. Release any unused reservation only after proving that attempt cannot complete. |
| Someone repeats a save with the same operation identity but a different target | Reject the changed request. Preserve the original outcome. |
| A member with source permissions removes a link while its owner is offline | Remove it locally and retain the exact release request. The target remains protected until the owner accepts that release. |
| A cancellation arrives while the consumer could still finish saving | Keep protection until cancellation is final and the save can no longer succeed. |
| The owner receives a reservation and a proven cancellation for the same attachment concurrently | Either order leaves no live protection for that cancelled attachment. A retry cannot recreate it. |
| The link changes from 7 to 8 and then to 9 or to empty before 8 is confirmed | Retain all earlier obligations. Once the saved use of 8 and its subsequent release are proven, release 7 and leave the final selection untouched. |
| An administrator restores one side to an earlier point than the other | Reconcile before allowing affected deletions or exposing a broken link. An absent record on the restored side is insufficient proof of removal. |
| A member can no longer read a target | Deny access to its contents. A permission change alone cannot release protection. |

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001** Owners MUST opt in by naming stable, public target types. Consumers MUST explicitly declare each protected target type on a required or optional direct dependency. The dependency alone grants no right to protect an object. Author checks, installation and upgrades MUST reject malformed declarations and agree on target types and supported SDK versions for the same evidence. An incompatible connection cannot create links. Plugins with no such declarations retain their existing behavior.
- **FR-002** Maxitor MUST provide one shared SDK contract for attaching, replacing and releasing links and one common owner-side deletion check. Installation MUST prepare each participating owner's storage once. Any number of eligible consumers can then join without changing that owner. The same valid public key MUST identify the same object across selection and opening, including keys containing a slash.
- **FR-003** New links MUST require active compatible installations, an approved direct connection, verified organization and caller, permission to change the source and permission to use the target. The existing gateway establishes who is calling. A supplied identifier cannot grant authority. Read-only Follow sessions cannot change links.
- **FR-004** Only an authorized actor for the exact source may change its links. Each consumer MUST distinguish its own installation, source and link slot. A slot holds at most one saved link. A change MUST still match the slot version the editor started with, even if the slot has since been emptied and reused. Reject a stale change without overwriting the winner. The owner MUST distinguish a continuing object from a new object reusing its identifier. An attachment generation can have at most one effective protection. Protection records MUST exclude titles, note bodies and arbitrary source content.
- **FR-005** The owner MUST check and reserve or remove the live object in one indivisible local operation. Several independent reservations can coexist. Removal and a reservation for the same object cannot both succeed. A reservation that wins immediately blocks removal, including soft deletion that would make the object unavailable. A removal that wins closes the object to new links. Pending and confirmed links both count.
- **FR-006** Before requesting protection the consumer MUST retain a recoverable intent. It may expose a saved link only after the owner reserves the target. If the owner is unavailable before reservation, reject the new link or replacement and keep unsaved edits. A reported failure MUST never turn into a saved link on reconnection. When the save outcome is uncertain, report it as pending and resolve the original operation before claiming success or failure. Once saved, the consumer MUST seek confirmation of that exact reservation, subject to the terminal outcome in FR-007. If saving fails, release requires proof that the save was cancelled and cannot still complete.
- **FR-007** Unlinking or deleting a source MUST take effect at the consumer before the corresponding protection is released. An authorized local removal may proceed while the owner is unreachable. Retain its release request until the owner can verify and accept it under current authority. Replacement MUST protect the new target before switching the source and release the previous protection only after the switch succeeds. A replacement MUST wait for confirmation of the new use before releasing the old one. If the owner already released the new use, its exact final acknowledgement plus the consumer's committed save and subsequent removal satisfy that condition. Missing evidence or cancellation cannot substitute for it. Every release applies to one specific attachment, even when the same source and target reconnect.
- **FR-008** Each operation MUST survive lost replies, duplicates, reordering and process restarts. An identical retry preserves the original decision without duplicating links or undoing later changes. A proven cancellation and a concurrent first reservation MUST settle to one cancelled outcome even if the owner had no previous record. On recovery, limit automatic retries, reconcile uncertain outcomes and surface cases that need operator attention. Elapsed time alone cannot release protection.
- **FR-009** Every operation that removes a protected target from use MUST refuse the affected change with a stable conflict code and a readable explanation. Check permissions before revealing a conflict. Make the refusal independent of source availability. Only a separate request through the core may reveal source details. Recheck the reader's current access to the exact target and each source. Omit restricted identities and counts. If verification is unavailable, show the reason without those details. A request outside the caller's organization MUST reveal nothing about whether the object exists.
- **FR-010** Notes MUST expose only the current published note as a target. Links follow its stable identity across text edits. Opening a link MUST check current read access to the source and target and lead to the exact published note. A link grants no permission and cannot open a later incarnation with the same key. Members may mark it for deletion in a private draft. Notes MUST check the entire resulting published set on [publication](../../packages/maxitor-plugin-template/src/maxitor_notes/actions/publish_notes_action.py) and [rollback](../../packages/maxitor-plugin-template/src/maxitor_notes/actions/rollback_publication_action.py), including after conflict resolution. A refused change MUST preserve the draft, published contents, revision history and existing references. Normal edits that keep the same target available MUST remain possible.
- **FR-011** Disabling, disconnecting or restarting either plugin MUST preserve outstanding protections. Re-enabling MUST recover the same relationships after checking current authority. Neither a missing response nor a missing consumer can authorize destructive cleanup.
- **FR-012** Upgrades, migrations, rollbacks and restores MUST preserve logical identities and unfinished operations across storage changes. Before enforcing protection on an existing relationship, account for every live link, including changes during migration. Hold affected destructive operations while evidence is incomplete. Refuse an unsafe switch before replacing the working installation.
- **FR-013** Removal of either plugin or an organization MUST be able to identify outstanding protections and halt before destroying a target, source or recovery evidence. Existing dependency and event obligations still apply. The removal workflow belongs to [#94](https://github.com/bystrovmaxim/gnomon/issues/94).
- **FR-014** Operators MUST have explicit authority in the affected organization to inspect unresolved operations, retry recovery or repair an abandoned reservation. Show the scope, state and last known outcome before repair. At the time of repair, verify the consumer's final cancellation of the exact operation and attachment generation. The save must be unable to complete. Reject stale evidence, missing proof and attempts to override a live link. Record the actor, scope, reason, time and outcome of every attempt.
- **FR-015** Owners and consumers MUST be able to keep their data independently. Each side commits only its own changes. The reference check on deletion MUST consult only the owner's protections for the specified organization and target. It MUST require no calls to consumers, central reference service, direct access to another plugin's data or working event delivery. Ordinary reads and unrelated edits MUST incur no extra reference lookups.
- **FR-016** The release MUST include reproducible owner and consumer examples, operator guidance for migration, recovery and repair, and a demonstration with a real Notes target and independent test consumers. Product names in the examples MUST have no special behavior in shared rules.

### Key Entities

- **Reference target** (`reference_target`) — a public object identified by organization, owning installation, type and stable identity, including which lifetime of the object the link addresses.
- **Reference source** (`reference_source`) — the consumer installation and its object in that organization. A source has zero or more distinct slots, one for each use such as an attachment.
- **Protected reference** (`protected_reference`) — the owner's record of one use. Each reference requires exactly one source slot and one target in the same organization. Each source and each target may have zero or more references. Sources and targets therefore have an optional many-to-many relationship. Each attachment in a slot has its own generation. During replacement the old and new targets may both be protected. A reservation is a pending protected reference. A released generation no longer blocks deletion.
- **Reference operation** (`reference_operation`) — a durable intent and its outcome. Each operation identifies exactly one source slot and one intended attachment generation. Only a replacement identifies a previous generation, exactly one. Each slot and each attachment generation may have zero or more operations addressing it. Retries keep the same operation identity.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001 · Last link.** Attempt deletion with two live links, with only the project link, while Projects is disabled and after both links are released. Expect three refusals followed by one successful deletion. Repeat with two slots on one source. Every blocked removal returns the same conflict code. Every refused publication or rollback creates zero revisions, loses zero draft changes and preserves all live targets. After a text edit, open the link from both the task and project in Now. Each opens the same published note in focus with the new text. Attempts to attach a draft-only note or historical copy leave zero reservations.
- **SC-002 · Independent adoption.** Install a third consumer after the owner is running. Compare the owner package, code, storage structure and configuration before and after. All four remain identical. The new link alone can block deletion. Repeat with required and optional dependencies. An optional consumer works before the owner is installed. It can create links only after authorized connection. Disconnect it and verify that existing links still block deletion and no new link is accepted. Compare author, installer and upgrade decisions for valid, malformed, indirect and incompatible declarations. Require agreement for every case. Existing plugins without declarations still pass their normal installation and use scenarios.
- **SC-003 · Competing changes.** Force both orders of attachment versus deletion using concurrent operations. Exercise replacement, source deletion, bulk removal, restoration, a duplicate request, a reused identifier and a stale release. Race two valid replacements from the same slot version. Expect one saved replacement and one conflict. After recovery only the winner retains protection for that slot. Repeat on distinct slots and expect two successes. Observe zero committed links to missing targets and zero releases of a later attachment.
- **SC-004 · Recovery.** Interrupt each participating operation immediately before and after each durable change. Drop each reply and restart each side with event delivery stopped. After service returns, every provable outcome converges to exactly one matching protection for each live use and zero for each cancelled or removed use. Once both participants and their records are available, retries leave zero duplicate links or stuck reservations. Race first reservation against final cancellation in both orders. Delay confirmation of 8 across 7 → 8 → 9 and 7 → 8 → empty. After recovery only 9 remains protected in the first case and no use remains in the second. Reconnect after a definite failure and verify zero delayed attachments. Remove a link during an outage and verify the owner still blocks deletion until it accepts the exact release. If evidence is missing, keep the protection in force for as long as cancellation remains unproven.
- **SC-005 · Access.** Repeat with two organizations using identical object identifiers. Try an unauthorized member, read-only follower, forged consumer, indirect dependency and stale repair. All attempts produce zero unauthorized changes and disclose zero restricted object or source details. Inspect the owner's protection records for test titles, bodies and private source fields. Expect zero copies. An editor who may inspect only one of two blocking sources sees details of exactly that one and can publish a corrected draft. If source permissions cannot be verified, the editor sees the reason for refusal and zero source details. Revoke read access before opening a saved link. Verify zero disclosed content and unchanged protection.
- **SC-006 · Lifecycle.** Exercise new and populated installations, disable and re-enable each side, change versions in both directions, restore each side separately and attempt plugin and organization removal with pending and confirmed links. Attempt a deletion before all existing links have been accounted for and verify that it is refused. Account for every original live link and reservation. Unsafe changes destroy zero protected objects. The unaffected organization retains its original state.
- **SC-007 · Independence and cost.** Repeat the protection and recovery scenarios with separate stores and with isolated areas of a shared store. Compare 1 and 32 distinct consumer installations in one organization, concurrent requests on one heavily referenced target and the same workload spread across unrelated targets. Report the number of consumers, links, concurrent operations, completed operations per second, median and 95th percentile response times. Each deletion contacts zero consumers, examines no unrelated installations and remains decidable when all consumers are offline. Ordinary reads and unrelated edits make zero protection checks. Record the commands and observed outcomes for both participants.
- **SC-008 · Reproducible examples.** Following only the published guidance, a second author can add a consumer, show one blocked deletion and successfully release the reference. An operator can account for every pre-existing use in a populated installation. Attempt repair with a missing record, a stale decision, an active link and a proven cancellation. Only the last attempt releases a reservation. All four attempts appear in the audit history.

## Assumptions

### Boundaries already agreed

- [#140](https://github.com/bystrovmaxim/gnomon/issues/140) supplies common SDK support and owner-local records. Each participating owner opts in once. Existing [plugin boundaries](../../docs/plugins/concept.md) and [access responsibilities](../../docs/plugins/responsibilities.md) continue to apply. The [existing prohibition on cross-plugin foreign keys](../../packages/maxitor/maxitor-core/maxitor/core/plugins/core_keys.py) remains in force. A protected link gives no additional right to read or edit either object.
- [#142](../093-optional-plugin-dependencies/spec.md) determines direct connections. This issue extends its FR-013 with a separate declaration for protected references. It preserves the existing rules for disabling a required provider. [#95](../091-plugin-events/spec.md) and [#143](../094-optional-event-subscriptions/spec.md) govern event delivery separately. This feature introduces no global registry, cross-plugin database constraints, shared transaction or new delivery mechanism.
- Notes and the private test consumers demonstrate the feature. Production Tasks, Projects and Calendar applications are outside this issue. Future implementations of plugin and organization removal must respect the protection decisions established here.
- Only the maintainer can approve mockups. Obtain explicit approval of each interactive desktop and phone flow before implementing it, including consumer pages, opening the published note, conflict messages, restricted details and operator controls. Return any changed flow for approval. Use the existing Maxitor components and [design process](https://github.com/bystrovmaxim/gnomon/issues/72). The maintainer [approved the four groups of mockups](verification.md#design-review) for desktop and phone.

### Working assumptions for clarification

The [clarification session](#session-2026-12-20) resolved the initial assumptions about connection changes (FR-001, FR-003, FR-011), Notes (FR-010) and recovery (FR-006–FR-008, FR-014). The [review decisions](plan.md#review-decisions) refine those requirements. Technical approval does not approve any interface.
