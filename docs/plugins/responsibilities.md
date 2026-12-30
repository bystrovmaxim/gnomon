# Core and plugin responsibilities

The core owns the workspace and the rules shared by applications. A plugin owns its records and decides what each authorized operation means. The shared panel is the core’s browser library. Using its controls gives an installed page the same behavior as administration pages.

Look up each call in the [Core API reference](core-api.md). Follow the [tutorial](tutorial/index.md) to see how the two sides work together.

## Choosing page controls

Before designing a screen, check the [Maxitor design system](../design-system/README.md). [Rule 72](../../.specify/memory/constitution.md#shared-user-interface-components) requires reuse when a control, supported variant or composition fits. The [review guide](../design-system/review.md) covers an isolated proposal for missing behavior and the evidence required before first use.

| Task | Shared implementation | Plugin responsibility |
| --- | --- | --- |
| Filter by owner | `PanelPage.filters` draws a `ChoiceFilter`, writes its query and handles the phone sheet. | Supply authorized owners, names and stable IDs. Apply the selection, including the empty set. |
| Show a comparison | The core owns both moments. The shell places the stepper in the action slot. | Read each permitted revision, identify changes and supply `changeFilterRows` and `ChangeStepper` where applicable. |
| Draw a page | `MaxitorCanvas` provides gestures, the camera and a moving field. A projected drawing supplies its own field. | Give each region its content, bounds and stable anchors. Keep controls in the [shell slots](../design-system/placement.md). |
| Show a personal card | The panel remembers the switch in the tab. The catalog uses the [temporary setting](core-api.md#card-preference). | Resolve the anchor against records the viewer may read. Return no card for a hidden or inaccessible target. |

## Connecting two plugins

Dashboard can show Overview on its own. Notes can gain a Dashboard page beneath each readable item without changing its code. [Chapter 17](tutorial/17-depending-on-another-plugin.md) shows both packages. The same rules apply to any pair.

| Decision | Owner | What to check |
| --- | --- | --- |
| Which integration is supported? | Consumer author | Declare the full provider ID and version range. For an optional dependency, also bind its short name in [passport 6](compatibility.md#optional-plugin-dependencies). Keep an independent entry point. Add navigation only for pages you need. |
| When does it connect? | Core and installer | Check the exact releases, required dependencies, range, cycles and approvals in this organization. Recheck the plan before activation. Preserve working selections on failure. Resolve each attachment separately. |
| Who consents? | Organization administrator | Review the effect in Settings → Plugins. Grant protected capabilities separately when the product supports them. Installing an optional dependency never approves the organization journal. |
| May this caller send this request? | Gateway and runner | Authenticate the original caller, enforce one direct hop and verify the delegated request before dispatch. Recheck the selected periods, membership, roles, grants and tab restrictions. |
| May this member read or change this item? | Provider | Check the current organization, action, role and object on every call. Filter lists before returning data. Protect writes during Follow. The consumer must also protect its own endpoint and return only the requested data. |
| What if the item disappears during a read? | Consumer page and host | The consumer discards stale results, clears sensitive content and reports the exact page scope. The host rechecks it, removes the denied page and keeps the tree usable. |
| What if the provider stops? | Consumer and runner | The consumer offers a retry with fresh authorization and keeps independent pages usable. The runner restores the selected release. The consumer never searches another organization or version. |

Use [discovery](core-api.md#discover-a-connection) to decide which controls to offer. A positive flag grants no access to records. An optional dependency alone grants no event subscription, journal access, SQL privilege or protected reference. For an ordinary link the consumer handles a missing item. To prevent deletion declare a [protected reference](protected-references.md) and guard the owner's destructive actions.

## Keeping another plugin's object available

Consider two tasks that use one note. Removing one attachment must leave the other intact. A private project using that note must still protect it when a reader cannot see the project.

| Participant | Responsibility |
| --- | --- |
| Plugin owning the target | Declare public target types. Check member access and the exact lifetime. Hold the reservation and refuse deletion, bulk removal or rollback while the lifetime is protected. Expose a registered internal panel for authorized reads. |
| Consumer plugin | Declare the direct provider and each use. Check source rights, preserve independent slot versions, save the business result with its local recovery steps and return only source details visible to this reader. |
| SDK | Provide local storage methods, owner decisions, consumer actions and recovery. Repeat a step for its original generation without creating another use. |
| Core, gateway and runner | Check the organization, selected versions, approvals, identity, purpose and exact request. Ask both sides before showing details. Keep another plugin's business data out of the registry. |
| Organization administrator | Review the effect on live connections in Settings → Plugins. A disabled plugin can still have live references. Re-enable it to resolve legitimate links. |
| Authorized operator | Inspect a specific reservation, retry exhausted work or redeliver a proved cancellation. Missing evidence keeps the protection active. |

[Build the two sides](protected-references.md) and read the [gateway and operator contract](core-api.md#protected-reference-requests). The [storage rules](versioned-storage.md#protected-references) apply equally when the participants use different databases. Removing an installed plugin and its organization data belongs to [#94](https://github.com/bystrovmaxim/gnomon/issues/94). Disabling a connection preserves its records.

## When a plugin requires an extension

The plugin author declares an [extension ID and version range](compatibility.md#requiring-a-core-extension) in passport format 4, 5, 6 or 7. The core checks the requirement against the platform inventory, reports the result to the organization and rechecks it before enablement. Organization administrators can retry an installation after the platform is compatible.

The platform administrator alone reviews the wheel, approves socket rights and runs setup. Setup writes the deployment directory and lock. A rebuild can reuse a complete prepared deployment. Do not assemble one by hand. A plugin owns its data and must use the [public API](core-api.md#installation-and-compatibility). Requiring an extension gives it no access to the extension's private schema, settings or core actions.

For event declarations, use format 5, 6 or 7 and SDK 2. The [events extension](../extensions/events/index.md) persists deliveries and the [operator view](../extensions/events/index.md#diagnose-a-writer) reports transport failures. The core authorizes every [administrative decision](core-api.md#gateway). Only an administrator of the affected organization in a writable tab can approve Event Log or stop retries for the current failed position. The operator's installation view grants no intervention rights.

## Who owns each decision

| Concern | The core must | The plugin must | The core must leave to the plugin | The plugin must leave to the core |
|---|---|---|---|---|
| Organization events | Verify the writer, resolve subscriptions and require separate consent for the journal. | Declare filters, bind a receiver and handle repeats safely. | The subscriber's own effect, saved results and history. | Queue storage, retry timing, authorization and process diagnostics. |
| Installation | Check the passport, versions, declared dependencies and schema. Build the frontend with the supplied panel. | Ship compatible sources, a lockfile, formats, navigation, actions and tables. | Domain schema design and the meaning of a record. | Provisioning, database roles, deployment and routing. Never install a second shell. |
| Identity and access | Authenticate the person, resolve organization membership and issue a scoped token. Check access before sending a shared destination. | Verify the token, audience, organization, roles and permission to read or change the specific object on every request. | Resource-level rules and the decision to withhold a record. | Sessions, identity, membership and token issuance. Never trust a role from the address. |
| Writes | Bind the tab, enforce its current revision and reject forbidden operations through the gateway and write check. | Send current tab headers, check the SDK guard before mutation, validate inputs and perform an authorized transaction. Refuse a failed check. | Conflict resolution, business invariants and the content of the write. | Ownership of the tab’s read-only state. Never switch to a service identity to bypass it. |
| Storage and time | Isolate schemas and provide membership, change time and watermark functions. | Scope reads, use the organization lock, preserve versions and bind SQL parameters. | Which records change together and what constitutes a conflict. | Core tables and other plugins’ databases. Use the declared functions and dependency APIs. |
| History | Own the moment, scale, comparison panes, reserved address fields and history controls. | Read the requested moment at full precision, declare supported comparisons and describe milestones. Recheck permission before a rollback. | The meaning of a milestone and any new publication produced by rollback. | Global time and comparison navigation. Never overwrite an old version to implement rollback. |
| Page and navigation | Render the frame, tree, profile, shared controls, responsive layout and current address. | Describe the page, actions, labels, filters and valid owner-relative destinations. | The content and state of each domain view. | Global menus, reserved query keys, browser history coordination and cross-owner access decisions. |
| Camera and selection | Supply gestures, zoom, fit, comparison tracking, group pointers, click feedback and return to the leader. | Supply scene bounds, stable anchors and meaningful locations even for virtualized rows. | What each anchor identifies and which records are visible. | Transmission and restoration of the camera. Never create a second Follow socket or synthesize remote clicks. |
| Follow | Select the active tab, maintain the group across supported reconnections and restrict writes in the follower tab. Stay on the last accessible page during a restricted visit and resume automatically. | Enforce the tab write check before advertising `follow-contract`. Answer `follow-anchor` from the caller’s permitted data for the requested moment. | Reading and validating the destination’s domain records. | Who follows whom, group membership and handover. Never reveal a restricted destination in an error. |
| Dialogs and live input | Mirror eligible visible controls passively. Exclude sensitive controls and keep remote interaction out of local submit handlers. | Use shared controls or supply identities for custom surfaces. Mark private regions and label sensitive fields correctly. | Meaning of custom fields and which records a dialog can resolve. Never execute the leader’s action again for a viewer. | Viewer rendering and removal on close. Never copy mirrored text into a form model, autosave or clipboard. |
| Drafts | Provide editor preparation and temporary per-tab recovery for participating editors. | Register dirty state and save, discard and restore callbacks. Keep persisted drafts author-scoped. | Draft format, validation, conflict handling and durable storage. | Handover sequencing. Never send private draft storage, credentials, file contents or recovery data to peers. |
| Notifications | Check the mounted source, render accessible cards, merge duplicates and handle dismissal. Keep person events in the tab session. | Call `useNotify()` with short plain text after a local result. Keep messages free of secrets. | What succeeded or failed and whether the operation merits a notice. | Sender, styling, position, lifetime and system events. Never impersonate another owner or broadcast a private notice. |

## Who records an event

The plugin chooses when to emit a fact and which fields are safe to share. It verifies the organization, completes the business action and calls the SDK logger. The core authenticates that writer and supplies scoped installation decisions. The [extension](../extensions/events/index.md) commits acceptance and the matching queue copies in its own PostgreSQL transaction. A business commit and an event receipt can be separated by a failure.

The subscriber verifies its delivery credential and owns its effect, deduplication and history. Only the approved journal can receive all enabled plugin sources, including future ones. An ordinary subscription can name the core or a direct plugin. Use format 6 or 7 to subscribe to a direct optional provider. Each `events.receives` rule selects public event, channel and level combinations from one named source. Even an event-name wildcard stays within that source's public offers. The [dependency chapter](tutorial/17-depending-on-another-plugin.md) shows a direct read and a receiver without sharing tables.

The core owns [permission periods](core-api.md#review-and-recover-an-event-subscription). The events extension owns queue positions, retries and retained outcomes. Neither exposes its private records to plugins. The subscriber stores its own receipts with its business changes so a retry can return the saved result. Keep the subscriber available when a provider is absent or incompatible.

An administrator reviews the effect of changing either plugin. A provider stays enabled while its withdrawal would strand pending deliveries to an enabled subscriber. Repair the receiver or review an eligible failed head, then request the change again. Confirmed loss of permission closes the affected work automatically. Restoration starts fresh and leaves the gap empty. Changing a subscription requires a reviewed release. There is no runtime rule editor or history replay.

## What a standard panel supplies

[Chapter 12](tutorial/12-presence-and-following.md) shows the full visit. A standard document, canvas and supported HTML controls get the core’s camera, pointer feedback and passive windows without a plugin-specific relay. A custom surface supplies stable record identities and a local way to locate them. The host never guesses permission from a visible label. It asks the owner through [the backend reads](core-api.md#follow-support-and-record-access) before transmitting a protected identity.

## Decisions in practice

**An administrator chooses a time in the journal.** [Event Log](../../packages/maxitor-plugin-event-log/README.md) checks access and reads the entries saved by that time. The core draws activity bars with counts from the plugin's [history action](../../packages/maxitor-plugin-event-log/src/maxitor_event_log/history/event_log_bars_action.py). The journal has no milestones. Open an entry in the list to see its details. Viewing the past leaves source items and deliveries unchanged.

**A user saves a note.** The panel exposes the current tab mode. Notes checks the object and the core’s write decision and saves the change once. A page can then call `notify("Draft saved")`. The frame labels the card with the mounted owner. A follower sees no copy of that notice. A refused write leaves the user’s draft intact.

**The leader opens a form.** The follower can see eligible live text in an accessible form. A password, one-time code or `data-follow-private` region stays hidden. Closing the form clears its passive preview. The viewer has no new record or draft. A custom canvas with no accessible element identity needs a locator or a card reader to supply that identity.

**The leader opens a restricted page.** The viewer stays on the last permitted screen with editing locked. Their browser receives no forbidden path, fields or pointer positions from that destination. When the leader returns, the core resumes the shared view. A different independent tab retains its own permissions.

## When adding a feature

If the behavior belongs to the workspace, add the contract once to the core or the shared panel and exercise it on an administration page and an installed plugin. If a decision depends on the meaning of a record, expose the narrowest data or callback the panel needs and test the rule in the plugin. Update [the reference](core-api.md) and this chapter in the same step. Keep proposals separate until callers can use them.
