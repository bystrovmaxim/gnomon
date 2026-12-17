# Core and plugin responsibilities

The core owns the workspace and the rules shared by applications. A plugin owns its records and decides what each authorized operation means. The shared panel is the core’s browser library. Using its controls gives an installed page the same behavior as administration pages.

Look up each call in the [Core API reference](core-api.md). Follow the [tutorial](tutorial/index.md) to see how the two sides work together.

## When a plugin requires an extension

The plugin author declares an [extension ID and version range](compatibility.md#requiring-a-core-extension) in passport format 4 or 5. The core checks the requirement against the platform inventory, reports the result to the organization and rechecks it before enablement. Organization administrators can retry an installation after the platform is compatible.

The platform administrator alone reviews the wheel, approves socket rights and runs setup. Setup writes the deployment directory and lock. A rebuild can reuse a complete prepared deployment. Do not assemble one by hand. A plugin owns its data and must use the [public API](core-api.md#installation-and-compatibility). Requiring an extension gives it no access to the extension's private schema, settings or core actions.

For event declarations, use format 5 and SDK 2. The [events extension](../extensions/events/index.md) persists deliveries and the [operator view](../extensions/events/index.md#diagnose-a-writer) reports transport failures. The core authorizes every [administrative decision](core-api.md#gateway). Only the affected organization can approve Event Log or stop attempts for one failed position.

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

The subscriber verifies its delivery credential and owns its effect, deduplication and history. Only the approved journal can receive all enabled plugin sources, including future ones. A broad ordinary subscription still covers only a direct source's offers. The [dependency chapter](tutorial/17-depending-on-another-plugin.md) shows a direct read and a receiver without sharing tables.

## What a standard panel supplies

[Chapter 12](tutorial/12-presence-and-following.md) shows the full visit. A standard document, canvas and supported HTML controls get the core’s camera, pointer feedback and passive windows without a plugin-specific relay. A custom surface supplies stable record identities and a local way to locate them. The host never guesses permission from a visible label. It asks the owner through [the backend reads](core-api.md#follow-support-and-record-access) before transmitting a protected identity.

## Three decisions in practice

**An administrator chooses a time in the journal.** [Event Log](../../packages/maxitor-plugin-event-log/README.md) checks access and reads the entries saved by that time. The core draws activity bars with counts from the plugin's [history action](../../packages/maxitor-plugin-event-log/src/maxitor_event_log/history/event_log_bars_action.py). The journal has no milestones. Open an entry in the list to see its details. Viewing the past leaves source items and deliveries unchanged.

**A user saves a note.** The panel exposes the current tab mode. Notes checks the object and the core’s write decision and saves the change once. A page can then call `notify("Draft saved")`. The frame labels the card with the mounted owner. A follower sees no copy of that notice. A refused write leaves the user’s draft intact.

**The leader opens a form.** The follower can see eligible live text in an accessible form. A password, one-time code or `data-follow-private` region stays hidden. Closing the form clears its passive preview. The viewer has no new record or draft. A custom canvas with no accessible element identity needs a locator or a card reader to supply that identity.

**The leader opens a restricted page.** The viewer stays on the last permitted screen with editing locked. Their browser receives no forbidden path, fields or pointer positions from that destination. When the leader returns, the core resumes the shared view. A different independent tab retains its own permissions.

## When adding a feature

If the behavior belongs to the workspace, add the contract once to the core or the shared panel and exercise it on an administration page and an installed plugin. If a decision depends on the meaning of a record, expose the narrowest data or callback the panel needs and test the rule in the plugin. Update [the reference](core-api.md) and this chapter in the same step. Keep proposals separate until callers can use them.
