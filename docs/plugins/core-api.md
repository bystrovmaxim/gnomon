# Maxitor core API for plugins

Use this page to find a contract. For a complete implementation, follow the [Notes tutorial](tutorial/index.md). For a design decision, see [Core and plugin responsibilities](responsibilities.md).

| I need to… | Start here |
|---|---|
| Show an action result to the current person | [Notifications](#notifications) |
| Know whether my plugin can run | [Installation and compatibility](#installation-and-compatibility) |
| Remove an installed plugin and track completion | [Review, confirm and handle refusals](#remove-one-installation) |
| Authenticate a request or call a dependency | [Gateway](#gateway) |
| Check an optional integration or handle a disappearing item | [Discover a connection](#discover-a-connection) |
| Keep another plugin’s object available | [Protected references](#protected-reference-requests) |
| Review a subscription or recover a failed delivery | [Event review and recovery](#review-and-recover-an-event-subscription) |
| Enable following and check a record | [Follow support and record access](#follow-support-and-record-access) |
| Save safely during Follow | [Writes and private editors](#writes-and-private-editors) |
| Read versioned data | [Organization and time](#organization-and-time) |
| Find an existing control and try its states | [Maxitor design system](../design-system/README.md) |
| Build the page, move or filter it | [Page and address](#page-and-address) |
| Follow a camera, card or field | [Canvas and shared views](#canvas-and-shared-views) |
| Supply the scale and comparisons | [History](#history) |
| Diagnose messages between the page and its host | [Transport](#transport) |

This edition covers Maxitor 4.29.0, `maxitor-plugin-sdk` 2.5.0 and `@maxitor/panel` 0.21.0. The core builds a plugin’s frontend with the panel it supplies. The plugin passport declares the compatible **core** range and SDK **major**. These numbers are independent of the plugin’s own version. If a page imports `useNotify`, require a core that supplies it, for example `requires.maxitor: ">=4.21,<5"`. An older frame can ignore an unknown message. An older panel package cannot build a named import it lacks.

## Notifications

Call `const notify = useNotify()` in a client component under `PanelDocument`. Call `notify(text)` after the action has produced its result. The call returns `void`. Use it for local feedback that remains useful if the panel changes. Keep field validation at the field.

```tsx
"use client";

import { Button, useMoment, useNotify } from "@maxitor/panel";
import { useTabReadOnly } from "@maxitor/panel/collaboration";

export function SaveDraft({ save }: { save: () => Promise<boolean> }) {
  const notify = useNotify();
  const readOnly = useTabReadOnly();
  const { at } = useMoment();
  const locked = readOnly || at !== null;

  return (
    <Button disabled={locked} onClick={async () => {
      if (!locked && await save()) notify("Draft saved");
    }}>
      Save draft
    </Button>
  );
}
```

The caller supplies a permission-checked `save` operation with the [write checks](#writes-and-private-editors) below. When it succeeds twice in the `notes` panel, the user sees **notes** and **Draft saved** on one card. Closing the card allows that message again. A different owner has a separate card. The host supplies the sender, icon, keyboard-accessible close button and position. The message stays in this workspace’s memory until dismissal or workspace teardown. It never travels to followers or into saved notices.

The host accepts plain text. It trims whitespace, collapses runs and drops one terminal full stop, preserving an ellipsis. The result must have 1–240 Unicode code points. Extra keys, control characters, directional overrides or isolates and inputs longer than 480 UTF-16 units are ignored. Markup is displayed literally. Keep secrets and private drafts out of messages. Only the core creates Follow and Take lead cards. Those cards survive reload in the tab’s session storage when available.

## Installation and compatibility

Maxitor 4.29.0 serves core passport format 2 at `GET /api/v1/core/passport`. It advertises plugin passport formats 3, 4, 5, 6 and 7 and supports SDK majors 1 and 2. [Extension requirements](compatibility.md#requiring-a-core-extension) affect whether a plugin can run. They grant no API, socket access or service tokens.

An organization administrator can inspect `GET /api/v1/organizations/{code}/plugins` and its `/{passport_id}` detail. They return `extension_requirements` separately from plugin dependencies. A legacy plugin returns `[]`. A missing release looks like this.

```json
{"extension":"probe","version":">=1.0,<2","installed_version":null,"status":"extension_missing"}
```

The other statuses are `compatible` and `extension_range`. A write can still fail if the platform has selected an incompatible update. See [immediate and queued refusals](compatibility.md#read-the-result-in-settings). Private core reads have no plugin route or token scope. A plugin cannot supply an extension profile or invoke setup over HTTP.

Start with the [Notes passport](../../packages/maxitor-plugin-template/src/maxitor_notes/maxitor-plugin.yaml) and the [schemas](../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/schemas). Use format 3 for a basic plugin, format 4 for extension requirements or format 5 with SDK 2 to [declare events](../extensions/events/index.md). Ship `maxitor-plugin.yaml` with a stable `id`, route `name`, package `version`, `sdk`, `requires`, direct `dependencies` and `backend.app`. Point `frontend.source` at the sources with their lockfile and `frontend.navigation` at the tree. If the plugin needs tables, supply `database.schema` and any `database.foreign_keys`. A plugin without tables may omit `database`. Use navigation format 4 for new pages. The reader also accepts 3. Plugin schema and foreign keys use format 1. Declare supported comparisons in `history.compare`.

Use [passport 6 and SDK 2.3](../../packages/maxitor-plugin-sdk/README.md#checking-an-optional-plugin-dependency) to declare optional providers. Keep the provider in its own distribution. In `plugin_requirements`, `dependency_problems` checks dependency IDs, names and version ranges. `project_problems` checks the local project's metadata before acquisition. `applicable_packages` applies environment markers and the declared SDK range. `check_separate_plugins` rejects packaging a known plugin as an ordinary Python dependency. To receive public events from an optional plugin, declare a separate rule in `events.receives` and require the [events extension](compatibility.md#optional-event-subscriptions).

From the checkout, with the workspace installed, this check reads the template without installing it in an organization.

```python
from datetime import date
from pathlib import Path

from maxitor_plugin_sdk.checks import check_plugin
from maxitor_plugin_sdk.date_bounds import parse

assert check_plugin(Path("packages/maxitor-plugin-template")) == []
assert parse("now-30d..now", date(2026, 11, 12)) == (date(2026, 10, 13), date(2026, 11, 12))
```

| Operation in [maxitor_plugin_sdk](../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk) | When to call and what comes back |
|---|---|
| `checks.check_plugin(root)`, `read_plugin(root)` | Before packaging, pass the directory holding `pyproject.toml`. The first returns a list of problems. The second also returns the parsed passport or `None` as the first element. Fix every problem. `maxitor-plugin-check packages/maxitor-plugin-template` runs `checks.main` and exits nonzero on errors. |
| `compat.build_refusals(core, plugin)` | Check the draft format, core range and SDK major before choosing an installation. The result is a list of refusals. |
| `compat.event_refusals(older, newer)` | Compare two public writer contracts. A breaking change on the same major release returns a tuple of refusals. |
| `plugin_schema.with_receipts(schema)` | The installer adds two organization-scoped receipt tables for a database subscriber. Keep delivery bookkeeping out of the plugin's own schema definition. |
| `plugin_schema.read_plugin_schema(path)`, `parse_plugin_schema(text)` | Inspect the declared model from a file or YAML. Both produce a `PluginSchema` containing `Table`, `Column` and `Key` definitions. Handle `PluginSchemaError` before deployment. |
| `GET /api/v1/core/passport`, `compat.CorePassport.of(document)` | Discover the target’s `version`, readable formats and SDK major. Check the returned document before assuming that a feature is available. |
| `checks.passport_problems(document)` | Validate one plugin declaration against its format and check dependency entries. A valid document gives `[]`. The project and wheel readers share this validation. |
| `core_target.select_core(version, core_wheel=None)` | Select the exact installed build or pass a local `Path` explicitly. Returns a `CoreTarget` with a passport and optional socket catalog. A different version without a wheel raises `LookupError`. |
| `core_target.core_from_bytes(data, requested)` | Inspect an already read Maxitor wheel against a `packaging.version.Version`. An older wheel without a catalog may still answer plugin checks. |
| `compat.inventory(extensions)` | Index `extensions.release.Release` objects by extension ID. Duplicate IDs raise `ValueError`. |
| `compat.extension_refusals(label, requirements, available, inventory_name="installed")` | Compare one plugin version's `extensions.requirement.Requirement` entries with that inventory. Missing or incompatible releases yield `Refusal` records identifying the affected requirement. |
| `compat.PluginPassport.of(document)`, `decide(core, plugins, extensions=())`, `decide_change(core, installed, change, extensions=())` | For installation tools, parse the plugin and its `Dependency` constraints. Test a full set or a proposed `Change`. An empty list passes. Each `Refusal` explains a mismatch. An offline result grants no runtime access. |

For detailed diagnostics the checker uses `retired_node`, `passport_role_problems`, `node_role_problems`, `opens_problems`, `navigation_problems` and `foreign_key_problems` on the corresponding declarations. `named_actions` extracts references, `action_names` discovers implementations and `source_problems` checks the two together. `find_cycle` returns a dependency cycle or `None`. `frontend.frontend_problems(root)` reports page layout violations. Prefer the combined check in plugin CI. See [the package walkthrough](tutorial/02-a-copy-of-the-template.md).

Use [passport 7](compatibility.md#protected-references) with SDK 2.4 for protected references. In `plugin_schema`, `with_references` attaches the declared roles to the validated business schema. The installer reads `reference_layout` for the expected columns, `reference_statements` for the ordered definitions and `reference_permissions` for the exact runtime privileges. Keep the SDK's reserved tables out of plugin migrations.

## Remove one installation

An administrator can permanently remove an enabled or disabled installation in the current organization. Use **Disable** to keep its data and **Drop** to dismiss a failed installation. The permanent operation erases the organization's managed rows in all verified releases of that installation, including drafts and revisions. It leaves other organizations, independent consumers' saved results, shared release infrastructure and backups intact. The plugin owner handles external data.

### Review the effects

Read `GET /api/v1/organizations/{code}/plugins` with the administrator's session. Copy the exact `installation_id` and `passport_id` from the selected installed row. On both POSTs use that session and the same live, writable tab's `x-maxitor-tab` and `x-maxitor-tab-revision` headers. A plugin token grants no removal rights. Keep confirmation private to the administrator. Follow, history and comparison views cannot submit it.

Send `POST /api/v1/plugins/preview` with the current installation. The identifiers below illustrate a disposable organization.

```json
{"code":"atlas","passport_id":"io.github.bystrovmaxim.notes","installation_id":"05bf47b7-44b2-45ab-93aa-66982755de62","operation":"remove"}
```

Show the release and the returned `removal` information before collecting a decision.

| Fields in `removal` | What to show |
|---|---|
| `organization`, `installation_id`, `title`, `name`, `state` | The organization and specific copy. Use the declared name for confirmation. |
| `required_by`, `lost_calls`, `lost_pages`, `surviving_pages` | Required consumers block removal. Explain which optional connections and attached pages disappear and which pages stay available. |
| `reference_status` | A verified `clear` permits this check to pass. An object in use, a pending release or an unverifiable participant blocks both sides. Show only the authorized details. |
| `storage_status`, `managed`, `external`, `storage_notice` | Show the reviewed boundary. If the status is `unverified` or `unavailable`, coverage is unknown even if both flags are false. |
| `closing_deliveries`, `closing_in_flight` | Count positions closed for this departing recipient. The second count is a subset of the first. |
| `reasons` | All blockers in decision order. The top-level `refusal` gives the first one. A blocked review has an empty `review`. |

The top-level `pending_events` counts deliveries owed to continuing recipients. In the packaged exercise the observer waited for one acknowledgement with a second Notes event queued behind it. The preview returned `pending_events=2` and no proof. After both acknowledgements, the observer retained both results and the administrator could review again.

### Confirm and follow progress

On a clear review have the administrator type the exact `name`, including case. Never trim, prefill, mirror to observers or persist the input. Send `POST /api/v1/plugins/remove` with the same identifiers, typed name and opaque one-use `review` returned above. Replace the placeholder with that value.

```json
{"code":"atlas","passport_id":"io.github.bystrovmaxim.notes","installation_id":"05bf47b7-44b2-45ab-93aa-66982755de62","name":"notes","review":"<review from preview>"}
```

The server commits the decision, closes live access and returns HTTP 200.

```json
{"state":"removing"}
```

Refresh the list by installation ID, including after a lost response. Never replay a confirmation against another copy. The installer continues in batches and can resume after a restart. Both `installed` and `removed` rows have an `installation_id`. An accepted removal adds `removal.requested_by`, `requested_at`, `completed_at`, `remaining_records` and `resumed`. A missing count means progress is unknown. A zero count still requires verification. Wait for `removed` with a completion time before installing a new, empty managed copy. Dropped failed installations have no removal details.

| Result | Next step |
|---|---|
| Invalid input or `name_mismatch` | Correct the text in the current review. |
| HTTP 409 with `dependency_cycle`, `needed_by`, `reference_in_use` or `reference_release_pending` | Resolve the named dependency or finish the [protected reference operation](#inspect-and-repair-a-reservation). Review again. |
| HTTP 409 with `pending_events` | Restore delivery to continuing recipients or choose the separately authorized [skip](#review-and-recover-an-event-subscription). Obtain a new decision. |
| `reference_unverified`, `events_unavailable`, `storage_unavailable`, `storage_unverified` or `removal_unavailable` | Have the operator restore the participant, [verified installation evidence or worker](../../packages/maxitor/tools/plugin-installer/README.md#track-and-recover-one-installation). Check again. |
| HTTP 409 with `stale_review` or `not_removable` | Discard the input and proof. Reload the selected installation. Only start a new review on request. |
| Lost session, tab or administrator access | Clear local intent and stop. Respect the ordinary access or absence response. |

Acceptance closes the departing receiver's pending positions and access, including its journal approval. Late replies cannot advance a replacement installation. Reinstalling a journal requires fresh approval. The core records `PluginRemovalStartedEvent`, `PluginRemovalResumedEvent` on takeover and `PluginRemovedEvent` on completion. They are internal lifecycle facts. Use the installation list for progress.

### Guard a write in the same transaction

The SDK module `installation_authority` reads `InstallationAuthority` from a verified bearer. It records the organization, installation, release and the start of the uninterrupted enabled period. Keep these original values with deferred work. Never replace them with a fresh selection when retrying.

In `installation_writes_domain`, `InstallationWritesDomain` exposes the check in `check_installation_write_action`. Call `CheckInstallationWriteAction` with `CheckInstallationWriteParams` for the target organization and, when available, the local installation ID. A successful `CheckInstallationWriteResult` contains the verified installation ID. An absent, disabled or different selection denies the write.

The `installation_write_storage` module supplies `InstallationWriteStorage` and `InstallationWriteStorageWrapper`. They use the existing write transaction to lock and read the selection as an `InstallationSelectionCoreEntity` from `installation_selection_core_entity`. Keep that transaction open through the mutation. A check on another connection cannot protect this write.

For a plugin with protected references, `plugin_schema.reference_inventory(roles)` returns one `ReferenceTableShape` per selected SDK table. The installer uses the columns, types, key and parent relationships to verify the physical tables before deletion.

## Gateway

After a reinstall, open the plugin from the current navigation tree. Each replacement has a new installation ID even when its name and version are unchanged. The shell binds object links to the original page and list owners with reserved `_installation_<name>` query parameters. The panel preserves these bindings across navigation. Leave them to the shell.

For the private `POST /api/v1/gateway/pass` request, forward the captured `installations` map keyed by short name, for example `{"installations":{"notes":"05bf47b7-44b2-45ab-93aa-66982755de62"}}`. After a reinstall the backend request returns HTTP 404 if the binding is absent or points to a different copy. Never replace a stale binding with the latest ID on behalf of an old link, tab or write. Start a new view instead.

The [Notes backend](tutorial/06-the-backend.md) shows token verification and the [server component](../../packages/maxitor-plugin-template/web/app/%5Borg%5D/notes/server.ts) shows the server-side read. The browser enters through Maxitor. Keep credentials server-side.

| Request | Caller and result | Failure |
|---|---|---|
| `/w/demo/notes/…`, `/p/notes/api/demo/…` | Use the first address for a workspace page. A browser read or write to the second reaches the enabled Notes version for organization `demo`. The gateway replaces the session cookie with a short-lived bearer token scoped to that plugin. A server-rendered panel forwards its incoming authorization only to its own backend via `MAXITOR_PLUGIN_API`. | Refuse an invalid session, mismatched organization or unavailable plugin. Never turn a failed read into a write. |
| `GET /api/v1/jwks` | Use `MAXITOR_CORE_JWKS_URL` to obtain verification keys. Verify EdDSA, expiry, audience (passport `id`), organization and actor before the action. Map verified roles with `roles.CORE_ROLES`. | Reject unknown keys, invalid tokens and a role that lacks permission. A hidden menu item provides no authorization. |
| `POST /api/v1/gateway/availability` | A backend sends its original bearer and `{organization, provider_id}`. The [availability module](../../packages/maxitor-plugin-sdk/README.md#checking-a-live-connection) exposes `GatewayClient.availability` and returns `Availability` with `available` and `attachments`. | `AvailabilityError` distinguishes a retryable failure from a 401 for invalid credentials or a 404 for an undeclared ID. |
| `/p/{owner}/api/{organization}/…` | Send the original bearer to the runner's gateway for a direct dependency. The proxy supplies the actual method, path and query. The provider receives a bearer for this request and the same actor. | 401 requires authentication, 403 refuses a write, 404 hides an inaccessible destination and 502 indicates a temporary failure. |
| `POST /api/v1/gateway/pass` | Private proxy call. The core resolves the current session, organization, selected plugin and requested backend or frontend page. Only the proxy gets an address and an original bearer. | Requests for this decision from outside the proxy return 404. |
| `POST /api/v1/gateway/exchange` | Private proxy call with `{token, plugin, organization, kind, method, scope, write}`. Only the proxy receives the selected address and scoped token. | A credential for one hop cannot start a second hop. Keep the original scope on retries. |
| `POST /api/v1/gateway/delegation/check` | The runner guard sends the delegated bearer, actual `plugin`, `release`, `organization`, `method` and `scope`. Only `{"accepted":true}` allows dispatch. | A stale selection, revoked membership or changed method stops the request. An unavailable verifier stops dispatch with 502. |
| `POST /api/v1/gateway/member-page` and `POST /api/v1/gateway/panel-open` | Private shell decisions. Direct links check the member and every current ancestor key. A panel open also verifies the source, live tab, view and write revision before and after list reads. | A missing page offers a link back to the organization. A temporary failure allows a retry. |
| `POST /api/v1/gateway/service-token` | A backend gives `{service_key, organization}` to obtain its own service token for work without a person. Keep the deployed key in the backend. | A wrong key or organization gives 401. Service access cannot replace a refused user mutation. |
| `POST /api/v1/gateway/service-token` for events | The SDK sends `{service_key, aud: "maxitor"}` for a token bound to the writer release, valid for 60 seconds. | Combining `aud` and `organization` returns 422. The writer credential covers submission and process health. |
| `POST /api/v1/plugins/events/journal/check` | The [Event Log backend](../../packages/maxitor-plugin-event-log/src/maxitor_event_log/journal_auth_coordinator.py) submits the organization code and signed proof for each request. The core returns the organization id, installation, grant generation and uncovered writer ids for an authorized reader. A worker receives no coverage details. |
| `POST /api/v1/events/delivery-token` | The [delivery worker](../extensions/events/index.md#run-delivery) checks its generation and requests the current internal receiver and a scoped token. | Only the selected worker can call this route. Each attempt checks the installation period, current release and any required journal approval. |
| `POST /api/v1/events/accept` | The SDK submits up to 100 organization events with its writer token. The [recording guide](../extensions/events/index.md) shows both sides of the exchange. | An `accepted` result confirms every matching queue entry. A `refused` result records a stable reason. Retry 429, 503 and uncertain results with the original ids. |
| `POST /api/v1/events/health` | The SDK reports its process counters, pending bytes, oldest pending time and safe error code. | The authenticated credential determines writer and process. The server timestamps reports. |
| `GET /api/v1/organizations/{code}/plugins/events/status` | Current organization administrator. | Queue diagnostics, local coverage and grant state. A missing extension returns `available: false`. |
| `GET /api/v1/events/status` | [Installation operators](../extensions/events/index.md#diagnose-a-writer) only. | Cross-organization counters, process reports and recent refusal ids. Read only. |
| `POST /api/v1/plugins/events/skip` | Current administrator in a writable tab sends `code`, `subscriber`, `position` and `event_id`. | Returns `stopped` and `fact_id` or 409 for a stale head. [Review the warning](../extensions/events/index.md#resolve-one-failed-delivery). |
| `POST /api/v1/plugins/events/journal/grant` | The reviewing administrator sends `code`, `installation`, `version_id`, `digest`, `review` and `confirmed: true`. | Use the same session and writable tab as the details request. A changed plan requires a new review. |
| `POST /api/v1/plugins/events/journal/revoke` | The administrator sends `code`, `installation`, `digest` and the active `generation`. | Access ends at commit. A stale generation returns 409. |
| `POST /api/v1/plugins/events/journal/check` | The protected journal backend submits `code` and the scoped signed `proof` on each read or delivery. | Rechecks current approval, installation, release and caller. Never cache a positive result across calls. |

An organization administrator calling `GET /api/v1/organizations/atlas/plugins/events/status` on a host without delivery gets HTTP 200 and `{"available":false,"queues":[],"resolutions":[],"sources":[],"journal":false,"thresholds":{}}`. Treat that result as unavailable. Only a successful inspection can establish an empty queue. The account menu uses `GET /api/v1/me`'s `event_operator` flag. The [status actions](../../packages/maxitor/maxitor-core/tests/test_event_operations.py) check the caller independently.

Use `MemberRole` for an active member, `AdministratorRole` for administration and `ServiceRole` only for explicit service actions. `NODE_ROLES` limits tree entries to person roles. The core keeps the collaboration socket and the pass, exchange, member-page and panel-open decisions private. A plugin calls the public gateway and uses the panel hooks.

### Discover a connection

A backend can ask about a direct dependency declared by its own release. In an AOA resource, create `GatewayClient(organization, bearer)` from `maxitor_plugin_sdk.availability` for this request. Use the verified organization code and the original token without its `Bearer ` prefix. `await client.availability(provider_id)` returns `Availability`. The client uses the runner's `MAXITOR_GATEWAY_URL` and sends no browser cookies.

For example, Dashboard calls `POST /api/v1/gateway/availability` with its original authorization header and this body.

```json
{"organization":"atlas","provider_id":"io.github.bystrovmaxim.notes"}
```

With compatible Notes enabled and its item node present, HTTP 200 returns this body.

```json
{"available":true,"attachments":{"item-dashboard":true}}
```

| Result | What the consumer can do |
| --- | --- |
| `available: false` | Keep the independent feature working. Every declared attachment is false. Only the administrator sees whether the cause is absence, disablement, a version mismatch or missing approval. |
| `available: true` and `attachments: {}` | Call the provider's API. The consumer declared no contextual page for this provider. |
| `available: true` and `attachments["item-dashboard"] == false` | The provider can serve API calls. Hide the branch whose parent or inherited key is missing. Other attachments have their own flags. |
| Both true | The branch exists. Check the current member and item before returning data, including from a direct URL. |

The keys are the consumer's local attachment IDs. The response carries no addresses, installed versions, inventory or diagnostic reasons. The administrator can inspect `optional_dependencies` in plugin details and the before and after effects in `POST /api/v1/plugins/preview`. The confirmation belongs to the reviewed change, organization and tab. A stale preview requires a new review.

**Read the item.** For `GET /p/notes/api/atlas/lists/list_items` send the original bearer from the backend to the same trusted gateway. Use the declared route name and verified organization. Follow `next` as `after` until the item is found or a complete list ends. Only the proxy exchanges the token. The delegated credential covers one hop, the exact method, path and query, the selected releases and the current actor. It expires within 60 seconds and no later than the original. The runner verifies it before dispatch. The provider still authorizes the action and item. Recheck current access on retries and after a long read. [Chapter 17](tutorial/17-depending-on-another-plugin.md#read-as-the-current-member) shows the resource.

**Handle errors.** `AvailabilityError.status` is the HTTP status. On `401` obtain a fresh authenticated request. Treat `403` as a refusal. An undeclared provider gives `404` even if it exists. `AvailabilityError.retryable` is true for `408`, `429` and server errors. The SDK maps transport failures and invalid responses to `502`. A permitted operation can also fail with 502 while a process or verifier is unavailable. Offer Retry against the same provider. Do not infer that an unavailable process has been disabled or switch to a service identity.

**Clear a denied page.** On definitive loss of the item, clear its title and data immediately. Call `const unavailable = usePageUnavailable()` during render and `unavailable({ item_id: item })` from the denial handler. The hook sends `panel.pageUnavailable` with the current `path` and exact `scope`. The host checks the mounted frame and revalidates the page before showing **No such page**. A late response must never repaint it. A temporary failure keeps a retry available. See [who owns each check](responsibilities.md#connecting-two-plugins).

### Event identities and scope

[Publisher and receiver examples](../extensions/events/plugins.md) use the writer's own service identity for intake. The delivery worker requests a short-lived credential with the authenticated target release, generation, organization and receiver path. The receiver checks the subject `core:events` and the sole role `events`. An ordinary user token cannot authorize a delivery. The worker credential cannot authorize user actions or a dependency exchange.

The [organization journal](../extensions/events/journal.md) requires its own grant. Its receiver gets the full declared plugin fields separately from verified metadata. For the [operator](../extensions/events/operations.md), an acceptance confirms the PostgreSQL decision and all eligible queue copies. The subscriber confirms its effect separately. Health reports contain diagnostics and no event payload.

`enabled-plugins` and `version-events` are private reads on `core-reads`. Only the approved extension can use them during a scoped decision. There is no plugin HTTP route for either operation.

### Review and recover an event subscription

An organization administrator can inspect `GET /api/v1/organizations/{code}/plugins/{passport_id}`. Look under `event_access.subscriptions` for the subscriber's rules and `event_access.event_effects` for both sides of a connection. Each rule has a release-local `ordinal`, filters, receiver, `optional` flag, `status`, `reason` and current `matches`. The `starts` map gives the inclusive start of each active optional match in UTC. The core compares the original `written_at` with this boundary. A positive discovery result alone grants no event access.

To review a change in Settings → Plugins, use the administrator's session and the current writable tab. Send its `x-maxitor-tab` and `x-maxitor-tab-revision` headers with `POST /api/v1/plugins/preview`.

```json
{"code":"atlas","passport_id":"io.github.bystrovmaxim.notes","operation":"disable"}
```

In this example the observer would lose three Notes deliveries. These fields from the response explain why the confirmation button is absent.

```json
{
  "refusal": "pending_events",
  "pending_events": 3,
  "review": "",
  "event_effects": [{
    "writer": "io.github.bystrovmaxim.notes", "subscriber": "io.test.optional-observer",
    "before_kind": "optional", "after_kind": "optional",
    "affected": 3, "in_flight": 0, "reason": "coverage_ended",
    "before": [{
      "writer": "io.github.bystrovmaxim.notes", "ordinal": 0, "optional": true,
      "events": ["ItemAddedEvent"], "channels": ["business"], "levels": ["info"],
      "receiver": "/events/item-added", "future": false, "sensitive": false,
      "status": "active", "reason": "connected", "matches": ["ItemAddedEvent/business/info"],
      "starts": {"ItemAddedEvent/business/info": "2026-12-20T10:00:00Z"}
    }],
    "after": [{
      "writer": "io.github.bystrovmaxim.notes", "ordinal": 0, "optional": true,
      "events": ["ItemAddedEvent"], "channels": ["business"], "levels": ["info"],
      "receiver": "/events/item-added", "future": false, "sensitive": false,
      "status": "inactive", "reason": "disabled", "matches": [], "starts": {}
    }]
  }]
}
```

The declaration stays optional. The proposed change removes its effective access. Each affected position counts once, including any `in_flight` subset. If the preview reports `events_unavailable`, restore inspection and review again. Do not infer a count.

Now inspect `GET /api/v1/organizations/atlas/plugins/events/status`. The excerpt below shows four outstanding positions. The first comes from a different, required writer. That event must finish before the three Notes deliveries can proceed.

```json
{
  "available": true,
  "queues": [{
    "organization": "00000000-0000-4000-8000-000000000001",
    "subscriber": "io.test.optional-observer", "writer": "io.test.optional-writer",
    "depth": 4, "age": 31, "position": 41,
    "event_id": "01a292e9-68e0-7000-8000-000000000041", "event": "ItemAddedEvent",
    "attempts": 2, "next_retry": "2026-12-20T10:05:32Z", "error": "timeout",
    "alarms": ["age"], "in_flight": false, "can_skip": true
  }],
  "resolutions": [{
    "organization": "00000000-0000-4000-8000-000000000001",
    "subscriber": "io.test.optional-observer", "writer": "io.github.bystrovmaxim.notes",
    "delivered": 40, "skipped": 0, "revoked": 0, "ineligible": 0
  }]
}
```

Prefer restoring the receiver so the worker can retry. Only an organization administrator in a writable tab can choose **Skip further delivery attempts**. Require `can_skip: true`, show the exact failed head and ask for confirmation. A first attempt awaiting a reply does not qualify. A previous attempt may already have saved its effect. Cancelling leaves the queue intact. For the decision above, send `POST /api/v1/plugins/events/skip` with the same tab headers.

```json
{"code":"atlas","subscriber":"io.test.optional-observer","position":41,"event_id":"01a292e9-68e0-7000-8000-000000000041"}
```

HTTP 200 returns `stopped: true` and a `fact_id`. An authorized repeat by the same administrator returns the same decision. The server rechecks position, identity, evidence of a failed send and current permission. A stale head returns HTTP 409 `stale_delivery`. A following tab gets HTTP 403 `following_read_only`. Ordinary members cannot inspect organization delivery status or skip an event. Installation operator access alone is read-only.

Once the queue clears, `resolutions` still shows counts by subscriber and writer within retention. `skipped` counts manual decisions, `revoked` counts confirmed loss of optional access and `ineligible` counts ended installation or journal access. Bodies, credentials and private attempt identifiers stay out of status.

Draining the queue never applies the blocked change. Request a new preview at zero and send its `review` with `code` and `passport_id` to `POST /api/v1/plugins/disable` from the same session and tab. A new affected arrival can invalidate the previous review even after it drains. On HTTP 409, inspect the current state and ask again.

## Protected reference requests

A [protected reference](protected-references.md) lets another plugin depend on an object remaining available. The core verifies a direct, approved connection in the same organization and the operation declared in both passports. The owner checks object access and decides whether deletion is safe. The consumer records the business decision. Event delivery can be offline throughout this exchange.

### Select a provider and use its API

`POST /api/v1/gateway/reference-provider` accepts the original plugin bearer and a body such as `{"organization":"atlas","provider_id":"io.github.bystrovmaxim.notes"}`. A successful reply contains `organization_id`, `consumer_organization_plugin_id`, `owner_organization_plugin_id` and the verified route name `owner`. Omitting `provider_id` resolves the consumer alone, so it can remove a local attachment during an outage. Credentials, membership, active releases, declared uses, compatible target types and approvals remain subject to checks. The caller cannot supply either installation ID as authority.

The following paths are relative to `/p/{owner}/api/{organization}/references/v1`. The SDK makes the requests through the gateway. The runner and the receiving SDK check the signed scope. The reserved paths are unavailable with an ordinary browser bearer. A named service performs settlement for its recorded decision. It cannot initiate a new attachment.

| Request | Purpose |
| --- | --- |
| `GET /targets/{type}?key=…&source=…&relation=…` | Resolve the allowed public key to its current `type`, `key` and `lifetime` before selection. |
| `GET /targets/{type}/open?key=…&source=…&relation=…&lifetime=…` | Open a saved lifetime with current read access. The owner supplies the registered panel path and query. |
| `POST /reserve` | Hold the exact target for the verified member, source, relation, slot, operation and generation before saving. |
| `GET /operations/{operation_id}/{generation}?step=…` | Read the decision for this consumer and one of `reserve`, `confirm`, `cancel` or `release`. |
| `POST /confirm`, `POST /cancel`, `POST /release` | Deliver the authenticated outcome `saved`, `cancelled` or `removed` for one generation. |

A key is an opaque query value of 1–128 non-NUL ASCII characters. Encode it once. The key `team/7` travels as `key=team%2F7`, while the literal `team%2F7` travels as `key=team%252F7`. Keep it out of the path. Repeated fields, extra identity fields and an altered query fail verification. `POST /api/v1/gateway/exchange` binds the purpose, method, exact path and raw query, body, organization, selected installations, releases, activation periods and principal. For a protected request the trusted gateway passes the exact body bytes in base64. The runner verifies the delegation again before dispatch. Forwarding a received delegation to a third plugin conveys no authority.

### Show a member what blocks deletion

An owner returns HTTP 409 `reference_in_use` and an opaque `target_locator`. Request `GET /api/v1/plugins/references/blockers` with that value in the `target_locator` query parameter under the current member's session. Treat the locator as a hint and keep it out of permanent links. The core rechecks the reader, asks the owner for `candidates` and each eligible consumer for `sources`. These calls are internal. Each consumer reads its own records under the current reader's rights.

The result can be `{"visible":[{"plugin":"Tasks","title":"Review 42"}]}` or `{"visible":[]}`. There is no count of hidden results. An empty list, an offline consumer or revoked read access never permits deletion. Keep the refusal visible. The user can revise the draft or ask an authorized colleague to check the attachment.

### Inspect and repair a reservation

Platform configuration grants individual operations using `MAXITOR_REFERENCE_OPERATORS`. Each comma-separated entry is `<organization UUID>/<account UUID>/<permission>`. Start with `inspect` for a specific active organization administrator. Grant `retry` or `repair` separately when needed. An administrator role alone is insufficient. Both write operations require inspection rights, the matching additional permission and a writable tab.

Use `GET /api/v1/plugins/references/operations` with `organization` and the owner's `installation` UUID. Narrow the request to a known pair with `operation_id` and `generation` together. The core returns `operations`, `can_retry` and `can_repair`. For an observed `reserved` generation the decision describes the consumer evidence available at review time.

| Decision | Safe response |
| --- | --- |
| `live` | Keep the protection. A normal saved attachment can be removed in the consumer. |
| `missing` | Preserve the reservation until a matching final decision is available. |
| `unknown` | The initial list has no decision yet. Verify this pair or retry eligible work from the list. |
| `cancelled` | Check the identities and reason. A verified, irreversible cancellation can be redelivered. |

`POST /api/v1/plugins/references/retry` requests another attempt for exhausted work using the initial `unknown` review. Send the same fields as in the example below except `reason`. A successful response is `{"outcome":"scheduled"}`. Scheduling leaves the owner's decision unchanged.

`POST /api/v1/plugins/references/repair` sends the original terminal cancellation again. Use the current inspection's `operation_id`, `generation`, `attempt_id`, `observed` and `review` unchanged. Include `code`, `installation` and a specific nonblank reason. The sample IDs and review below illustrate the wire format. Always obtain a fresh live review for the operation.

```json
{
  "code": "atlas",
  "installation": "d3d38f48-5ae8-4267-abad-d0e6dd831663",
  "operation_id": "aed85f7c-1c2c-458d-8957-2c7c78660886",
  "generation": "12bc3c92-6da6-45ca-8d55-e8c7a4ba6677",
  "attempt_id": "94d9a775-46d6-4aa8-99d0-4a0568412469",
  "observed": "reserved",
  "review": "ada5cb2e90a4bdceada5cb2e90a4bdceada5cb2e90a4bdceada5cb2e90a4bdce",
  "reason": "The consumer cancelled the interrupted attachment before the save."
}
```

After both sides verify the evidence, the owner records the cancellation and the response includes an audit receipt.

```json
{
  "outcome": "repaired",
  "audit": {
    "operator": "d19ad2e8-975a-4d31-8b29-4321789fc413",
    "recorded_at": "2026-12-20T08:40:00Z",
    "reason": "The consumer cancelled the interrupted attachment before the save."
  }
}
```

The core rechecks the review and current authority. The consumer must prove the exact operation can never save. The owner checks the original generation before recording a repair. If cancellation cannot be proved, refuse repair and leave protection in place. A mismatched or stale review returns HTTP 409 `reference_review_stale`. Inspect again after a change of release or activation period.

Use `attempt_id` to trace the decision. When the core refuses the request before contacting the owner, the restricted `maxitor.references.interventions` log records the actor's `account`, `organization`, `installation`, `command`, `attempt_id`, `operation_id`, `generation`, `observed`, `recorded_at` and safe `reason` and `outcome` codes. It excludes the operator's free text and the review value. The owner has no row for that refusal. When the owner decides a repair attempt, it stores the original reason and its own `cancelled` or `refused` outcome in `reference_repair_attempts`. The accepted cancellation and its audit commit together. Retrying the same reviewed attempt after a lost reply returns the original result.

The SDK reserves `pending`, `evidence`, `reschedule`, `redeliver` and `repair` for scoped coordination by the host and participating backends. They confer no general operator access. See [the installer procedure](../../packages/maxitor/tools/plugin-installer/README.md#protected-reference-maintenance) for holds, restore and reconciliation.

## Follow support and record access

The host calls the enabled plugin’s backend as the relevant organization member. Use the short plugin name for `{owner}` and the organization code for `{organization}`. Authenticate the gateway bearer and require the current member’s access on both reads. See the [Notes routes](../../packages/maxitor-plugin-template/src/maxitor_notes/app.py) and [the working visit](tutorial/12-presence-and-following.md).

| Request | When to serve it | Success and fallback |
|---|---|---|
| `GET /p/{owner}/api/{organization}/follow-contract` | Declare support once per enabled backend after protecting all mutations and preparing dirty editors. | Return HTTP 200 with exactly `{"version":1}`. The version is an integer. An unavailable route, a different shape or an unsupported version leaves Follow unavailable for that destination. An existing follower waits on the last accessible page. |
| `GET /p/{owner}/api/{organization}/follow-anchor` | A record pointer, selection, card or anchored preview needs a grant. Read `page` relative to the plugin, the stable `anchor` and optional UTC `at`. Resolve them against the caller’s permitted data. | Return HTTP 200 with `{"readable":true}` for a readable anchor. Otherwise return `{"readable":false}` or refuse the read. The core checks both people. Missing evidence withholds the record without interrupting the page. |

For example, `GET /p/notes/api/acme/follow-anchor?page=%2Fitems%2Fledger%2Fpublished&anchor=revision%3A3` can return `{"readable":true}` if revision 3 is current and readable on that item. For historical comparisons the core supplies the moment for the relevant side. A difference view can also resolve a removed record in the earlier snapshot. The response carries a decision only. Render card content from the viewer’s own records.

Notes 0.16.0 supports the tab write check. Notes 0.17.0 adds record grants and 0.18.0 adds private editor recovery. The host can mirror ordinary windows on a compatible earlier panel without upgrading the plugin. It cannot infer permission to read a record from its position on screen.

## Writes and private editors

Use [@maxitor/panel/collaboration](../../packages/maxitor-panel/src/collaboration.ts) in the browser and [follow_guard](../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/follow_guard.py) in the backend. A page can become read-only between opening a form and submitting it.

1. Call `useTabReadOnly()` during render. Disable editing when it is true or when permissions or the selected moment forbid editing. Check again on submission. Another tab can remain writable.
2. Spread `...tabWriteHeaders()` into the headers of **each** user mutation at send time. It supplies `x-maxitor-tab` and `x-maxitor-tab-revision`. Never cache the values in a draft.
3. After authentication, check `await FollowGuard(jwks_url, audience).refusal(bearer, organization)` immediately before the mutation. Pass the token without the `Bearer ` prefix, the passport ID as audience and the route’s organization code. The SDK calls `POST /api/v1/presence/plugin-write` with `{token, organization, audience}`. HTTP 200 with an empty JSON object returns `None` and clears this check. An unexpected response fails closed. Refuse `following_read_only` and `tab_write_refused`, including stale state and transport failures. Apply domain permissions, version checks and the transaction as usual.
4. For an unsaved editor, `useFollowEditor(dirty, save, discard)` registers callbacks while dirty. `save()` resolves to true on success. Returning false stops the transition. `discard()` explicitly abandons local changes. To recover an editor after handover, call `usePrivateDraft(id, dirty, value, restore)` with a stable editor ID and a cloneable value. Set `draftRecovery` on the document only when **all** writable editors participate. The temporary copy belongs to this tab and page, side and moment. Reloading the entire tab loses in-memory drafts.

The host maintains `TabContext`. `tabContext()` reads the current snapshot and `watchTab(listener)` returns an unsubscribe function. The frame drives `setTabContext`, `preserveDrafts` and `resolveFollowEditors` with `EditorChoice` (probe, save, discard). Plugins must leave those transitions to the host.

## Organization and time

Use the version’s `MAXITOR_PLUGIN_DSN` and the functions below through its search path. Bind values in SQL. Only trusted constants may supply expressions, aliases and version-table names. Read [versioned storage](versioned-storage.md), [reading](tutorial/04-reading.md) and [writing](tutorial/05-writing.md) for complete transactions.

| Need | Call and result |
|---|---|
| Resolve the route | `member_organization(code, account)` returns the organization ID for an active member. Run `core_functions.MEMBER_ORGANIZATION_SQL` with the code and account. Stop on a missing result. `is_member(organization, account)` checks current membership. |
| Show an author at a moment | `member_name(organization, account, at)` resolves the historical name. The SDK’s `core_functions.member_name` builds the SQL expression from three trusted references. Keep missing names empty or use the page’s fallback. |
| Serialize writes | In the transaction, `change_time(organization)` takes the organization lock. `change_time_sql(["note_versions"])` builds a query that also advances past the plugin’s last change. Supply **all** relevant version tables and bind the organization ID as `$1`. Share this value across the whole write. |
| Detect new data | `watermark(organization)` gives the latest core change. `watermark_sql(version_tables)` also includes the plugin’s changes and can return SQL `NULL` before the first one. Invalid table names raise `ValueError`. |
| Select versions | `moments.moment_text(expression)` builds SQL for a UTC timestamp with six fractional digits. `in_force("n", "$2::text::timestamptz")` gives the predicate for a version at that moment. `overlaps(alias, start, end)` selects candidates for an interval. Invalid aliases or parameter forms raise `ValueError`. Always add organization and object visibility conditions. |
| Apply a calendar filter | `date_bounds.parse(value, today)` gives inclusive date bounds. `within(moment, bounds)` tests a timestamp. `resolve(bound, end, today)` resolves a single edge. `shift(day, n, unit)` and `period_edge(day, unit, end)` handle moving periods. An absent bound is open. Keep a filter day distinct from an exact historical instant. |

## Page and address

`frameInstallations(query, current)` in `@maxitor/panel/address` retains the shell’s current `_installation_<name>` values when the page changes its query. Use the panel router for navigation. A bookmark for a removed installation cannot silently address a replacement.

For an entire dialog that must remain private, pass `followPrivate` to `Dialog`. Follow omits the window and its dimensions. This keeps another administrator’s read-only profile at its own size during confirmation.

Import from [@maxitor/panel](../../packages/maxitor-panel/src/index.ts) unless a subpath is named. Hooks run in client components inside the document. See [the tree](tutorial/07-a-place-in-the-tree.md) and [the page](tutorial/08-the-page.md).

| Contract | Use and effect |
|---|---|
| `PanelDocument` | Wrap the layout once, for example `<PanelDocument build="0.18.0">{children}</PanelDocument>`. It loads tokens and `@maxitor/panel/panel.css`, runs the provider and announces readiness. `lang` defaults to English and `prefixSegments` to one organization segment for a plugin. [Card preference](#card-preference) is local to the tab by default. |
| `PanelPage` | Supply a `title` and content. Add `filters`, `layers`, `bar`, `actions`, `history`, `readCard`, `stepper` and `onMilestoneAction` as needed. The host and shell reserve space and render the controls. Use `FilterSection` with `ChoiceFilter`, `TextFilter`, `RangeFilter` and `FilterRow`, `Layers` with `LayerOption`, `BarSection` with `ButtonSection`, `ChoiceSection` or `SwitchSection`, and `PageAction` for page operations. |
| `usePanelPath()`, `usePanelQuery()` | Read the owner-relative path and `Query` string map, including an optional `at`. `momentFrom(query)` also works on the server and returns the exact string or `null`. Keep the original precision. |
| `usePanelRouter()` | For a discrete action use `router.push({ path: "/items", query: { view: "table" } })`. Use `router.replace({ query: { ...query, search: "pay" } })` while typing. Supply the full desired query. A missing path keeps the current path. A follower cannot redirect the host. |
| `usePageUnavailable()` | Report a definitive loss of the current item with its exact scope. The host validates `panel.pageUnavailable` and rechecks the page. [Example](../../packages/maxitor-panel/README.md#when-a-selected-item-disappears). |
| `useOpenPanel()` | Ask the host to open an authorized page, for example `open("core", "/settings/plugins", {})`. Use the owner and its internal path. The host checks access and permitted dependencies. An inaccessible target must never be assumed open. |
| `isReserved(name)`, `LAYER`, `PAINT` | The host owns `at`, `mode`, `from` and all leading underscores, case insensitive. Changing them through the page router throws in development and is reported and ignored in production. The shell uses `layer` and `paint`. |
| `openDatePicker(options)`, `openDateRangePicker(options)` | Pass `DatePickerOptions` or `RangePickerOptions` with the appropriate `Anchor` and optional `Preset` choices. Await a `Bound` or `Range`, or `null` on cancellation. `readRange(value)`, `writeRange(range)` and `resolveBound(bound, end, today)` convert address values and edges. `inRange(day, range)` tests a row. |
| `readNumbers(value)` and `numberIn(value, range)` | Read numeric endpoints or test a row against a range. An open endpoint becomes `null`. Use the same encoding in a custom filter as in the shell. |

For a `ChoiceFilter`, supply stable keys in display order. With `const keys = ["mina", "sam"]`, `filterOn(undefined, keys)` returns both keys, `filterOn("", keys)` returns an empty set and `toggleFilter("mina", keys, "sam")` returns `null` to remove the parameter. [Try these states](../design-system/page-controls.md) with **Authors**. In the phone filter sheet, Escape closes an open date picker first and returns focus to the selected bound. Another Escape closes the sheet and returns focus to **Filters**.

The [address helpers](../../packages/maxitor-panel/src/shell/address.ts) are available at `@maxitor/panel/address`. `filterOn` reads an option set, `toggleFilter` writes a change, `chosen` and `isMissing` handle absent choices, and `writeChoice` and `writeNumbers` serialize options and ranges. `withParam(query, name, null)` removes a parameter. `filtersOn` counts active filters and `visibleRows` returns matching rows and a remaining count. `reservedIn`, `changedReserved` and `checkWrite` protect host names. The shell uses `actionsShown` and `milestoneActions` to choose eligible controls.

## Canvas and shared views

| Contract | Use and effect |
|---|---|
| `MaxitorCanvas`, `useCanvas()` | Wrap content in a canvas with its world `Bounds`, optional label and `initialCamera`. Inside it, read the `Camera` and viewport. `toCanvas(point)` and `toScreen(point)` translate a `Point`. Account for the shell’s `Insets`. The shared canvas publishes pan and zoom. Its single dot field follows the scene. |
| `CanvasProjection` | If a drawing controls its own camera, pass `projection` to `MaxitorCanvas`. Set `active` on the drawing that owns the zoom controls. Supply its zoom `range`, `fit()` and `apply(camera)`. In `subscribe(change)`, report the initial fitted camera and later changes, then return an unsubscribe function. Use `encode` and `decode` to convert zoom between drawing and room coordinates. The projected drawing supplies its own moving field. The canvas suppresses its background image. See the [diagram adapter](../../packages/gnomon-graph-viewer/src/panel/camera.ts). |
| `register(locator)`, `locate(anchor)` | A `Locator` returns bounds or `null` for a stable anchor. Return the unregister function from your effect. `fit(bounds)` fits the region, `show(point)` reveals a point and `bring(anchor)` attempts to reveal the named target. Missing anchors must remain inaccessible. |
| `Card`, `Dialog`, `Button`, `EmptyState` | Render standard content, modal actions, controls and empty results. `ButtonProps` includes native attributes and the shared variant. Use `Icon` with an `IconName` and check dynamic names with `hasIcon`. `PersonDisk` uses the shared palette through `personColour`. |
| `DataTable` | Supply rows, total, a stable row key, position and typed `Column` definitions with `CellKind`. `LIST_HEAD`, `LIST_ROW`, `LIST_WIDTH` and `listHeight(rows)` keep list bounds aligned with camera tracking. |
| `PanelPage.readCard` | Resolve a shared card or tooltip from the **viewer’s** authorized records by anchor and kind. Return no details for an unknown or hidden record. Closing it clears the shared target. |
| `usePersonalCardsEnabled()` | Read the viewer’s preference before showing a local hover card. The default is `true` outside a card provider. |
| `usePersonalCards()` | For a drawing with its own switch, read `enabled` and call `setEnabled(on)` to change the preference. Use `pin(anchor)` to keep a card selected and `pin(null)` to release it. The hook returns `null` outside a card provider. |
| `useSharedDialog(anchorOrNull)` | For a custom dialog, publish its stable identity or close it with `null`. The return value identifies the remote dialog, if any. Resolve it using current access. `useSharedDialogFields(anchor, fields)` exchanges declared non-secret `DialogFields`. `useSharedDialogInputs(anchor)` returns approved passive `DialogInput` values for that remote dialog or `undefined`. Never feed them into the local editor or its submit handlers. |

The standard panel handles cameras, pointer movement, click feedback and supported windows. A viewer may temporarily move their own camera and return to the leader. A restricted destination leaves the last accessible page in place. The core resumes when the leader returns to a permitted page. Cursors belong to the connected Follow group only. Preserve stable anchors across renders. Mark sensitive regions `data-follow-private` and use correct password and one-time-code semantics. Never send the contents of a private draft store. Eligible visible input may be previewed while the form is open.

### Card preference

`PanelDocument` accepts the optional boolean `persistCardPreference` from `@maxitor/panel` 0.21.0, supplied by Maxitor 4.29.0. If the page passes this prop, set its minimum compatible core to 4.29.0 or later. Omit it on a normal page. The personal hover-card switch then reads, updates and listens for changes to `maxitor.personalCards` in the tab’s session storage. The [catalog layout](../../packages/maxitor/maxitor-core/web/app/%28examples%29/layout.tsx) uses a temporary setting.

```tsx
<PanelDocument build="sample" prefixSegments={2} draftRecovery={false} persistCardPreference={false}>
  {children}
</PanelDocument>
```

With `false`, the switch starts on. Calling `setEnabled(false)` turns it off in the mounted example. A fresh document starts with it on again. The [card tests](../../packages/maxitor-panel/tests/anchored-cards.test.ts) verify zero storage reads or writes for that switch, even when the tab already stores an off preference. The option only affects this switch. It grants no record access and leaves the page’s `readCard` checks in place. Without a card provider `usePersonalCards()` returns `null`. Older panel types reject the prop.

## History

Start with [Now and the past](tutorial/09-now-and-the-past.md), [history on the scale](tutorial/10-history-on-the-scale.md) and [comparisons](tutorial/11-comparing.md). Page read access applies independently to each moment and every returned record.

| Contract | Use and effect |
|---|---|
| `useMoment()`, `useWatermark(listener)`, `useBackToNow()` | Read `MomentContext`. `at` is the current pane’s moment or `null` for now. `against` is the other moment. Diff draws B against A. Side by side gives each pane its own `Side` (`a` or `b`). `milestone` identifies an exact match. Refresh live data when the watermark listener receives a timestamp. Invoke the returned Back to now function after an authorized publication. |
| `PanelPage.history` | Describe reading, bars, milestones, card actions and supported `Comparison` values in `PageHistory`. A page may narrow `COMPARISONS` (`diff`, `side_by_side`) within the passport. `NO_HISTORY` offers no comparison. Declare each `Kind` with a term, definition, `Tone`, `Look` and `Lead` from `TONES`, `LOOKS` and `LEADS`. Each `MilestoneAction` names its kinds and action. A rollback is a new authorized write. |
| Python `history.bars_of(versions, start, end, width)` | Pass authorized `Version` records covering the interval. Get a list of `Bar` counts of additions, changes and removals over `(start, end]`. Width is in seconds and must be positive. Use [history format 2](../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/schemas/history-2.schema.json) for returned data. |
| `@maxitor/panel/history` | Represent a `Milestone` with a `BadgeIcon` from `BADGE_ICONS`. Build its card from `CardBlock`, `LinePart` and `Chip`. `barsOf(value)` validates bars or returns `null`. `acceptMilestones(value, setup)` separates kept and refused data. `blocksOf(value)` returns accepted blocks. `inForce(milestones, moment)` finds the applicable milestone or `null`. |
| `historyOf(value)`, `checkHistory(history, allowed)` | The frame parses the declaration or receives `null`. It then checks `HistoryAllowed` actions and comparisons and gets `kept` and `refused`. Omit unsupported capabilities. |
| `useCounts(counts)`, `useChangeStep(listener)`, `usePanelHidden(anchors)` | Report totals to the scale, receive a step of −1 or +1, and declare filtered anchors for comparison tracking. `countsOf(entries)` totals each `Change` status. Render `StatusIcon` or `StatusDisk`, use `CHANGE_SIGN` and build the complete filter with `changeFilterRows(present)`. |
| `ChangeStepper`, `DiffCard`, `VersionsBetween` | Turn ordered `ChangeEntry` values into `ChangeLine` rows with `changeLines`. With changes available, `nextChange(position, by, total)` wraps and `stepperText(position, total)` labels the position. A `DiffTarget` holds `Difference` or `ChangedPart` details. `shownValue(value)` formats a field. Supply `Between` entries to show intervening versions. |

For example, `changeFilterRows(["added", "removed"])` returns all four [change rows](http://localhost:3000/design-system#page-controls/status). Changed and Unchanged have `absent` set to `true` and keep their signs. Use the resulting rows as the `Changes` section. In comparison mode pass the page’s `ChangeStepper` to `PanelPage.stepper`. The shell hides page actions in that slot. Escape in the change list restores focus to its toggle.

## Transport

For diagnosis, see [the protocol](../../packages/maxitor-panel/src/protocol.ts). The hooks and shell above send these messages. Plugin code does not need to implement a parallel connection. The receiver requires `trusted(event, expectedWindow)`, checking the origin and exact mounted peer. `pageMessage(data)` parses a `PageMessage` and `coreMessage(data)` parses a `CoreMessage`. Invalid messages return `null` and have no effect.

| Direction | Messages and meaning |
|---|---|
| Page → host | `panel.ready` identifies the build, shell and draft capabilities. `panel.title` and `panel.history` declare the page. `panel.notify` requests a local notice. |
| Page → host | `panel.navigate` changes the page address. `panel.open` requests another owner. `panel.now` asks for the live moment. `panel.keys` forwards a scale step. `panel.counts` gives comparison totals. |
| Page → host | `panel.hidden` lists filtered anchors. `panel.pointer` and `panel.choose` report hover and selection chains. `panel.shown` reports which target the page could reveal. |
| Page → host | `panel.motion` carries a scoped pointer or its removal, `panel.card` a shared surface or its closure, and `panel.camera` a frame with the cause of movement. |
| Host → page | `panel.location` sets the path, query and moment context. `panel.watermark` signals a change. `panel.mark` highlights or clears a chain. `panel.bring` requests movement and `panel.step` advances comparison selection. |
| Host → page | `panel.peers` updates group pointers. `panel.leaderCard` and `panel.applyCamera` apply the permitted card and camera for this scope. Ignore obsolete scopes. |

The following integration helpers are for the host and shared panel implementation. Their package exports let those two parts use exactly the same definitions.

- `@maxitor/panel/protocol` defines `CameraFrame`, `CameraPane`, `CameraFrames`, `SharedCard`, `PaneCards`, `AnchorPoint`, `PanelFocus` and `PeerPoint`. `cameraFrame(value)` checks the shape. `cameraScope(path, query, at, side)` separates views. `CANVAS_BACKGROUND` and `PANEL_VIEWPORT` identify coordinate spaces. Respect `MAX_HIDDEN`, `MAX_CHAIN`, `MAX_ANCHOR` and `MAX_KINDS` when declaring data.
- `@maxitor/panel/keys` maps `stepOfKey(event)` and `changeStepOfKey(event)` to a direction or `null`. `STEP_KEYS` and `StepKeyName` describe the supported arrow keys. The shell leaves text editing and slider input alone.
- `@maxitor/panel/windows` defines `Field`, `Surface`, `FormPreview`, `Previews`, `WindowBox` and `WindowLayout`. `watchForm`, `FormMirror` and `passiveInput` prepare a passive view. `observePanelFocus`, `reflectPanelFocus` and `watchGroupPointers` carry selection and pointer feedback. The host also owns the private `panel.tab`, `panel.followEditor` and `panel.escape` relays.

## Keeping this reference current

A proposal in the [concept](concept.md) or an issue is a plan until its contract ships. Starting with #76, update this reference and the [responsibility chapter](responsibilities.md) in the same step as a changed contract. Include a real call, outcome, access and failure cases, the compatible versions and a check against the implementation. The [coverage test](../../tests/scripts/test_plugin_core_api.py) checks public names, messages, plugin routes and links. The [tutorial tests](tutorial/13-tests.md) describe the behavioral checks.
