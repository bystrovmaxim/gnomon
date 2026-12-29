# Feature Specification · Remove a plugin from one organization

**Feature Branch** `feature/issue-94-remove-organization-plugin`

**Created** 2026-12-21

**Status** Implementation in progress · Desktop and phone mockups approved

**Input** [Issue #94](https://github.com/bystrovmaxim/gnomon/issues/94) · Step 15 of [Maxitor plugins](https://github.com/bystrovmaxim/gnomon/issues/72)

Alpha and Beta use the same release of Notes. Alpha's administrator wants to stop using it. **Disable** keeps Alpha's drafts, published notes and history for later. **Remove** permanently erases them from Alpha. Beta can keep reading and editing its own notes throughout. A later installation in Alpha starts empty.

For example, Tasks can work without Notes, but a saved task may still link to a note. As long as that link exists, neither plugin can be removed. An independent plugin counting changes to notes keeps its count when Notes goes away. If it is still waiting for a change that Notes already sent, the administrator must let that delivery finish or resolve it first.

## Clarifications

### Session 2026-12-21

- Q: What happens to copies left by previous plugin versions? → A: Remove every copy belonging to this installation across all versions managed by Maxitor. If any copy's ownership is uncertain, refuse before starting. Other organizations and backups remain untouched.
- Q: What if a plugin stores organization data in its own external database? → A: Maxitor removes the installation and its managed data. The plugin owner remains responsible for external cleanup. Maxitor neither deletes external data nor waits for proof of its deletion.
- Q: When can Notes be removed if Projects requires it and is already being removed? → A: Projects blocks removal of Notes until Projects reaches `removed`. The administrator must then review and confirm removal of Notes again.
- Q: What if Projects is already being installed when another administrator requests removal of Notes, which Projects requires? → A: Refuse the removal while installation is in progress. Success preserves the dependency. Failure clears this blocker and allows a fresh removal request.
- Q: Must the administrator confirm again if someone saves a note while the removal dialog is open? → A: No. Ordinary edits alone leave the review valid. Cleanup includes every in-scope change saved before the installation enters `removing`. Recheck all blockers and reviewed consequences at confirmation.
- Q: Which versions belong to one removal? → A: Each scope record belongs to exactly one installation and one release of its plugin. Either can have zero or many records. Acceptance requires one record per distinct selected or previously used release, including a verified empty release. Returning to a release does not duplicate that pair.

## User Scenarios & Testing

### User Story 1 - Understand the consequences before committing (Priority P1)

As an organization administrator, I want to know what will disappear, what will keep working and what I must resolve before I can remove a plugin.

**Why this priority** A mistake can destroy the organization's work. Blocking conditions must be visible while the installation is still usable.

**Independent test** In Alpha, review an enabled Notes installation from Settings → Plugins. Repeat with a disabled installation, a required dependent, an optional connection and an ordinary member. Have a second administrator request removal while the required dependent is being installed. Test both successful and failed installation. Compare the installation and its contents before and after each refusal.

**Acceptance scenarios**

1. **Given** a current administrator in a writable tab, **when** they review removal, **then** the review identifies Alpha, the plugin and version, its exact confirmation name, the loss of current and historical data managed by Maxitor, affected integrations and whether removal can proceed. It explains when the decision becomes irreversible.
2. **Given** two installed plugins that require Notes, one of them disabled, **when** the administrator requests removal of Notes, **then** both plugins are named as blockers. Neither is removed or disabled automatically. Disabling both still leaves the requirement in force. Each remains a blocker throughout its own removal, even after a restart.
3. **Given** a plugin with only an optional Notes integration and no unsettled work, **when** its administrator reviews the loss of Notes, **then** the review names the features that will disappear. Cancelling leaves the integration intact. Confirming removes only the integration from the other plugin. Its independent pages and records remain usable.
4. **Given** a cancelled review, a mismatched name, a member without administration rights, a read-only tab or a review that lost its authority, **when** someone attempts removal, **then** no removal starts and no data or permissions change as a result.

### User Story 2 - Resolve obligations without losing other people's work (Priority P1)

As an administrator, I want Maxitor to protect objects used elsewhere and account for work already accepted by other plugins.

**Why this priority** A plugin can be a source and a recipient at the same time. Erasing either side too soon could leave a broken link or a result that nobody can confirm.

**Independent test** Use two plugins connected by an optional integration. Exercise the following cases independently as owner, consumer, sender and recipient. Compare saved results, outstanding work and who may see the details.

**Acceptance scenarios**

1. **Given** a task that uses a published note, **when** an administrator tries to remove either Tasks or Notes, **then** the protected link blocks both attempts, even if a participant is disabled. After detaching the link, removal still waits for the owner's acknowledgement.
2. **Given** an unsettled reservation, pending replacement or incomplete information about a participant, **when** removal is reviewed, **then** Maxitor explains why it cannot establish that removal is safe. It preserves recovery evidence and reveals no restricted object details.
3. **Given** a remaining subscriber with queued or unconfirmed deliveries that would lose authorization, **when** the sender is reviewed, **then** removal waits. Existing delivery continues under its current permissions. Resolving the last affected delivery does not start removal. A fresh review and confirmation are required.
4. **Given** a plugin being removed as a subscriber, **when** removal starts, **then** its subscription period ends. The review shows how many outstanding deliveries will close. They cannot be retried or replayed on reinstall. Earlier results outside the removed plugin survive. Its separate obligations as a sender were checked first.
5. **Given** a new dependency, link, delivery, version or permission change between review and confirmation, **when** the old decision is submitted, **then** changed consequences invalidate that decision. A new review shows the current effects. Competing removal and attachment attempts cannot both succeed. An ordinary edit alone leaves the review valid. If that edit creates a protected link or a delivery that would lose authorization, the corresponding protection still applies.

### User Story 3 - Remove the installation while the organization keeps working (Priority P1)

As an administrator, I want to confirm once and leave the page while Maxitor clears the installation in the background.

**Why this priority** A large installation must not hold up the administrator or interrupt another organization.

**Independent test** Upgrade Notes in Alpha, retaining a copy in the previous version. Use Notes in Alpha and Beta with drafts, revisions and similar titles. Give Alpha enough records for several batches. Confirm removal in Alpha with `notes`. Keep an earlier tab open and publish an edit in Beta during the work.

**Acceptance scenarios**

1. **Given** an eligible enabled or disabled installation, **when** the exact name and current review are accepted, **then** the administrator sees `removing` before cleanup finishes. The plugin leaves Alpha's navigation. Members, old tabs, saved links and background activity can no longer read or change Alpha's business data through that installation.
2. **Given** an installation being removed, **when** the page is closed and reopened, **then** its remaining record count is available. Repeated requests create no second removal. Cancellation, enabling, updates and reinstallation are unavailable during cleanup.
3. **Given** cleanup in Alpha, **when** Beta reads, edits and publishes, **then** Beta keeps its installation, settings, links and history, including its new changes. Unrelated features in Alpha remain available.
4. **Given** the last record managed by Maxitor has gone or the installation had no such records, **when** Maxitor verifies completion, **then** the installation appears once under Removed, with the administrator and completion date. A fresh installation starts with empty Maxitor-managed storage. Old object links, deliveries and removal requests cannot affect it.

### User Story 4 - Recover and verify the outcome (Priority P2)

As an administrator returning after an interruption, I want an honest measure of what remains and a final record of completion.

**Why this priority** Partial deletion cannot be undone. An interruption must not leave the organization with an unusable installation indefinitely.

**Independent test** Interrupt a large removal after confirmation, during a batch and after the last batch. Restart the application and the data service separately. Let two workers try to continue the same removal.

**Acceptance scenarios**

1. **Given** an interrupted removal, **when** services recover, **then** Maxitor resumes automatically from the remaining work. Already completed work stays complete and an interrupted batch can safely be repeated.
2. **Given** two workers or a repeated completion attempt, **when** they reach the same installation, **then** only one worker proceeds at a time. There is one completion record and no deletion from another installation.
3. **Given** a temporary failure to read progress or finish cleanup, **when** the page is reopened, **then** it shows that work remains or progress is unavailable. It never substitutes zero for unknown progress. Once the service recovers, the administrator can distinguish a resumed removal from a completed one.

### Edge Cases

| Situation | Expected outcome |
| --- | --- |
| The display title is Notes and the declared name is `notes` | Show the exact name. Blank, partial, wrong-case or padded input cannot confirm removal. |
| A protected link is hidden from the administrator | Explain the blocking condition without exposing private titles, identifiers or hidden counts. |
| The last visible link disappears while release is pending | Wait for matching evidence from the owner. An empty list alone proves nothing. |
| The delivery queue changes after review | Reassess the affected work, including an item behind an unrelated one. Never skip work as a side effect of removal. |
| Projects requires Notes and its installation has already started | Refuse removal of Notes and let the installation finish. If it succeeds, Projects still requires Notes. If it fails, recheck all other conditions on a new request. Neither outcome triggers removal. |
| Projects requires Notes and its last batch has finished, but completion is still unverified | Keep Notes unchanged. Projects remains a blocker until its state is `removed`. Never start a previously refused removal automatically. |
| A member saves a note while the administrator types the plugin name | Include the note in cleanup without another confirmation if the reviewed consequences remain unchanged. Reject writes from the moment the installation enters `removing`. |
| A restart happens between the last deletion and completion | Verify emptiness again and finish once. A previously refused request never starts by itself. |
| A member is following someone else or viewing the past | Viewing information confers no permission to initiate or confirm removal. |
| The plugin uses both managed and external storage | Explain which data Maxitor erases. Leave external cleanup to its owner and exclude backups. |
| A plugin uses an external database and has no records managed by Maxitor | Check dependencies, deliveries and protected links as usual. Once accepted, close access through the installation and finish without waiting for external cleanup. |
| A previous release contains a copy whose installation cannot be verified | Refuse before entering `removing`. Leave every version intact, including the current one. Require a new review after resolving ownership. |
| The package is still used elsewhere | Keep it available to other organizations and preserve their separate access and records. |

## Requirements

### Functional Requirements

- **FR-001** Only a current administrator of the selected organization in a writable, live tab may start removal. Both enabled and disabled installations qualify. Recheck authority when the decision takes effect.
- **FR-002** Provide a review identifying the organization, installation, release, exact plugin name, irreversible data loss, optional changes, delivery effects and blockers. Make clear that the deletion guarantee covers only data managed by Maxitor. Keep Disable distinct. Recheck the exact name and reviewed consequences at confirmation. Cancellation before acceptance changes nothing.
- **FR-003** Refuse removal if a plugin in the same organization requires the target and is in `installing`, `enabled`, `disabled` or `removing`. Name every such dependent. An accepted installation takes priority over a later removal request. A failed installation stops blocking at `failed`. A dependent being removed stops blocking only at `removed`. Never remove another plugin automatically.
- **FR-004** Detach optional connections only when removal starts. Remove their dependent entries and access together while preserving independent behavior and previously saved results elsewhere.
- **FR-005** Check both sides of each affected protected relationship. Refuse destruction while there are active uses, reservations, uncertain saves, outstanding releases or missing proof. Preserve recovery evidence. A failed review leaves the working installation unchanged. Apply current visibility rules to all explanations.
- **FR-006** Account for queued and in-flight work in both directions. Block loss of delivery rights for a continuing subscriber until each affected position is resolved under the existing rules. Only the existing separately confirmed decision for an eligible failed delivery may skip further attempts. Removing a subscriber closes its own period and all its outstanding deliveries. Preserve completed effects elsewhere and ignore late replies. Preserve unrelated ordering, prior outcomes and separate journal permissions.
- **FR-007** Recheck all affected participants, permissions, dependencies, protected links and delivery obligations together at confirmation. Refuse removal if a new blocker appears or the reviewed consequences have changed. Ordinary business writes alone do not invalidate the review. Include all in-scope writes completed before the transition to `removing`. Record that transition durably before erasing any record, end business access and prevent new work for that installation. Accept at most one removal. A confirmation attempt with the correct name consumes that review. After a blocker or failed recheck, even if conditions return to their earlier values, require a new review. A typing error alone may be corrected.
- **FR-008** Return control without waiting for deletion. While `removing`, prevent cancellation, new installation, activation and release changes. Keep administrative progress accessible independently of the plugin.
- **FR-009** Before accepting removal, identify every copy that Maxitor manages for this installation across current and earlier plugin versions. Refuse if this inventory is incomplete or ownership is uncertain. Erase that installation's current records, private drafts and history in every identified version. Preserve other installations, shared metadata and backups. Leave external databases and third-party sources untouched. External cleanup belongs to the plugin owner and is never a condition for completion. Respect internal relationships. Process bounded batches, by default at most 1,000 records each, with a configurable pause between them. Allow ordinary work between batches. Keep shared resources available to other organizations.
- **FR-010** Resume accepted work on startup and check for unfinished removals every minute. Allow only one active worker per installation. Recover from interruption without a second confirmation or an assumed record count.
- **FR-011** Report the total remaining records across all versions in scope and distinguish unavailable progress from completion. Only verified absence of all scoped records permits `removed`. Record start, actual resumption and completion for the selected installation. Show who requested removal and when it completed. Preserve the installation's history entry without retaining the erased business contents there.
- **FR-012** Allow installation again after completion under normal marketplace rules. Start a distinct installation with empty Maxitor-managed storage. Old credentials, object links, messages, retries and late responses cannot reach it, even with the same release and object key. A bookmark to the plugin home may open the current installation after fresh authorization.
- **FR-013** Provide the review, blocked reasons, typed confirmation, progress and removal history on desktop and phone. Support keyboard use, focus return, narrow screens, long names, loading, read failures and loss of access. The maintainer reviews both sizes before production interface work.
- **FR-014** In the administrator and plugin author guides, explain what Maxitor erases, what the plugin owner manages externally, how to resolve blockers, how to recognize an interruption and where to verify completion.

### Key Entities

- **Organization installation** — one organization's installation of a plugin across upgrades and rollbacks. Reinstallation creates a new identity.
- **Removal review** — the consequences and blocking conditions shown to the administrator for that installation and the current writable tab revision. Switching into Follow and back invalidates the review.
- **Protected reference** — a confirmed or unsettled use of an object that must be resolved at both ends before destructive removal.
- **Delivery obligation** — an accepted event awaiting a specific recipient's outcome under an existing authorization.
- **Accepted scope** — immutable evidence of each verified installation and release pair at acceptance. Both relationships are required. The selected release always contributes a record.
- **Removal progress** — current and historical records still to erase across versions of the selected installation in Maxitor-managed storage. Installation history remains separately available.

## Success Criteria

### Measurable Outcomes

- **SC-001 · Scope.** Remove Notes from Alpha after an upgrade while Beta uses the same release. Save a note in Alpha after the review opens without changing any dependency, protection or delivery obligation. Confirm once and verify that a further save is refused as soon as removal starts. Compare both organizations before and after. The removed installation has zero drafts, publications and revisions left in either release, including the new note. Backups are unchanged. Beta loses zero records and can publish during cleanup. Unrelated Alpha data and existing results in other plugins remain unchanged. Repeat with a plugin using external storage only. With all obligations resolved, removal completes without an external cleanup request or acknowledgement. Verify that external records are unchanged.
- **SC-002 · Refusals.** Each unauthorized, invalid, stale, blocked or cancelled request starts zero removals and deletes zero records from the target. With two administrators, verify refusal while a required dependent is installing and again after successful installation. Repeat with a failed installation. With no other blockers, only a fresh review and confirmation can start removal. Also test refusal while the dependent is disabled, during cleanup and after its last batch but before completion. After it reaches `removed`, verify that the target stays unchanged until a fresh review and confirmation. Exercise two optional connections, a live link, a pending release, an unavailable participant and an older copy of uncertain ownership. In the last case, verify that both releases retain all their data. Repeat with a protected link or a blocking delivery created after review but before confirmation. Both attempts leave the installation intact. Verify all authorized explanations and zero restricted object details.
- **SC-003 · Delivery.** Test an affected delivery waiting behind another, a delivery awaiting acknowledgement and removal of the recipient. Each accepted delivery has one outcome. No implicit skip, duplicate result, replay on reinstall or automatic switch after a refusal occurs.
- **SC-004 · Batches.** With 2,501 eligible records of one kind and the default limit, observe at least three batches, none larger than 1,000. With cleanup paused before its first batch, the request has already returned, the installation is inaccessible and unrelated work can finish. Progress reaches zero only after every kind of record has been erased.
- **SC-005 · Recovery.** Across the three interruption points in Story 4 and two competing workers, the next startup or minute check picks up unfinished work once services are available. Each accepted removal produces one start and one completion. Interrupted work leaves no missing or duplicated outcomes.
- **SC-006 · Return.** A second installation starts with zero previous drafts, publications and revisions in Maxitor-managed storage. Replaying an old request or object link can neither read a replacement object with the same key nor change any record. Its prior removal appears once in installation history.
- **SC-007 · Usability.** Complete the five [marketplace removal states](../073-plugin-marketplace/mockup/index.html) and the additional dependency, delivery and protection cases using a desktop keyboard and a phone. Confirm that a reviewer can identify the organization, what is lost, the exact name and any required next action in every applicable case. No confirmation is possible in a read-only view.
- **SC-008 · Guidance.** Using only the published instructions, a second administrator can distinguish disabling from removing, reproduce a blocked attempt, resolve it and verify an empty reinstallation in a disposable organization. A plugin author can identify which records will be erased and which records must survive. An operator can verify that an interrupted removal resumed and finished once.

## Assumptions

- [Marketplace](../073-plugin-marketplace/spec.md), [optional dependencies](../093-optional-plugin-dependencies/spec.md), [event delivery](../091-plugin-events/spec.md), [optional subscriptions](../094-optional-event-subscriptions/spec.md) and [protected references](../095-protected-plugin-references/spec.md) provide the current rules. Apply them to removal without inventing a second way to repair a link or skip a delivery.
- Notes, Tasks and Projects illustrate the behavior. Every eligible plugin follows the same contract. The walkthrough uses disposable local organizations. No existing organization is a test target.
- The scope is removal of one installation. Dropping a failed installation that never stored organization data keeps its existing behavior. Organization deletion, global package removal, external storage cleanup, restoring erased content, deleting another plugin's results and general upgrade management are outside this issue.
- Planning will record the storage, scheduling, documentation and release checks specified in #94.

## Design approval

On 2026-12-21 the maintainer approved the [interactive mockup](mockup/index.html) for desktop and phone. Its 22 scenarios cover all four groups in Preview.

| Group | Approved scenarios |
| --- | --- |
| Settings · Plugins | Installed plugins, plugin details, checking removal, read-only view, lost access |
| Cannot remove | Required dependency, protected link, pending release, unavailable link status, pending delivery, changed review |
| Review and confirm | Type the name, exact match, disabled installation, subscriber removal, long plugin name |
| Removal and history | In progress, resumed, progress unavailable, removed, available again, fresh installation |

Use the approved screens for FR-013 and SC-007. The mockup uses sample data and simulates cleanup. Verify the actual behavior separately. Bring any new or materially changed screen back to the maintainer for review.
