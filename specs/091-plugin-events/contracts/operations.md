# Installation, operations and Event Log

[Plan](../plan.md) · [Authority](authority.md) · [Delivery](delivery.md) · [Verification guide](../quickstart.md)

## Operator settings

The values below reproduce the [measured stand](../quickstart.md#phase-9-run-on-16-december-2026). Check the same workload on the target hardware before choosing deployment limits. Reject missing required settings, invalid decimals, negative retention, zero limits and reused process credentials. Keep private profile settings in the extension binding and process settings in typed startup configuration.

| Setting | Owner | Stand example and meaning |
| --- | --- | --- |
| `MAXITOR_EVENTS_INSTALLER_KEY_SHA256`, `MAXITOR_EVENTS_RUNNER_KEY_SHA256`, `MAXITOR_EVENTS_WORKER_KEY_SHA256` | Core web | Verifiers synchronized into `platform.event_service_keys` on startup. Supply a distinct lower-case SHA-256 hex digest of each service key, excluding the file's trailing newline. |
| `MAXITOR_EVENTS_CORE_URL` | Core writer processes | Internal origin for service tokens, submissions and health reports. The local default is `http://127.0.0.1:8020`. Plugins use the runner's gateway URL. |
| `MAXITOR_EVENTS_DATABASE_URL` | Delivery worker | PostgreSQL address such as `postgresql://127.0.0.1:5432/maxitor` without credentials, query or fragment. The selected deployment supplies the private extension login. |
| `MAXITOR_PLUGIN_RELEASE`, `MAXITOR_EVENTS_GENERATION` | Plugin runner | The active receiver checks its release id and selected generation against each delivery credential. |
| `MAXITOR_EVENTS_WEB_KEY_FILE`, `MAXITOR_EVENTS_INSTALLER_KEY_FILE`, `MAXITOR_EVENTS_RUNNER_KEY_FILE`, `MAXITOR_EVENTS_WORKER_KEY_FILE` | Corresponding core process | Supply only its own private service key file. The runner passes only the plugin version's own service key to the backend. |
| `MAXITOR_EVENTS_DEPLOYMENT` | Plugin runner | The runner supplies a release-specific deployment fingerprint only to an active SDK 2.x writer. The SDK uses the existing service key and gateway URL. |
| `MAXITOR_EVENTS_DRAIN_TIMEOUT_SECONDS` | Plugin installer | `60` seconds on the stand. Positive limit for pausing and confirming [outgoing events](delivery.md#upgrading-a-writer) before an upgrade. |
| `MAXITOR_EVENTS_MAX_BATCH` | Extension profile | `100` records per submission. |
| `MAXITOR_EVENTS_MAX_PER_SECOND` | Extension profile | `100` records per authenticated writer per second, aggregated across processes. |
| `MAXITOR_EVENTS_KEEP_DELIVERED_DAYS` | Extension profile | `7` complete days minimum after resolution. One value for all subscribers. Cleanup also requires a closed and fully resolved partition. |
| `MAXITOR_EVENTS_QUEUE_ALERT_DEPTH` | Extension profile | `10` pending copies in a queue. |
| `MAXITOR_EVENTS_QUEUE_ALERT_SECONDS` | Extension profile | `30` seconds since acceptance of the oldest unresolved event. |
| `MAXITOR_EVENTS_ATTEMPT_ALERT_COUNT` | Extension profile | `3` failed attempts at the same head. |
| `MAXITOR_EVENTS_PENDING_ALERT_BYTES` | Extension profile | `1048576` outstanding bytes for a process. Set the threshold below the SDK memory limit. |
| `MAXITOR_EVENTS_OPERATOR_ACCOUNTS` | Core web configuration | Comma-separated list of distinct platform operator account UUIDs. Empty grants no access. Never infer a platform operator from an organization role. |

The extension requires all seven settings as ASCII decimal strings of at most 19 digits. The [binding](../../../packages/maxitor-extension-events/src/maxitor_events/settings.py) accepts batch sizes from 1 to 100 and pending byte warnings from 1 to 8,388,607. Retention accepts 0 to 9,223,372,036,854,775,807 days. Zero still requires a closed, fully resolved partition. Rate, queue depth, age and attempt count accept 1 to 9,223,372,036,854,775,807. All endpoints are inclusive. A process report becomes stale at 45 seconds.

The SDK bounds the transient buffer at 1,024 entries and 8 MiB of canonical JSON, with at most 1 MiB per record. PostgreSQL owns the only durable queue. A stop or full buffer before commit can lose a fact. The SDK logs independent failure codes and ids. The extension enforces batch and rate limits. The worker applies retention after resolution. Validate alarm settings at startup. All warning thresholds are inclusive.

Use separate protected installer, runner and worker key files with a verifier provisioned by the core operator. A failing writer reports local errors independently of acceptance. The authenticated `POST /api/v1/events/health` operation accepts counters, pending bytes, oldest pending time and safe failure codes for the calling process only. The server timestamps each report. Report at startup, about every 15 seconds and on failure. At 45 seconds without a report the process is stale. No user-provided writer identity, paths or event fields. Persist the last report, mark stale reporting explicitly and clear an alarm only on a healthy observation. A write failure, permanent refusal or limit rejection raises an immediate alarm. Other alarms start at the configured threshold. Show the same counts, times and stable codes on Plugins and in operational logs.

## Installation review

Extend the existing `PluginDetailsAction` and `PluginsPage.tsx`. Before approval group the selected plugin version's incoming event names, channels and levels by verified writer. Mark sensitive channels, wildcard filters, their current matches and future access without another installation. Show a wildcard with zero matches explicitly. The graph and preview use the same decision. Cancellation changes nothing. A declaration or activation failure identifies the version and conflict without leaking fields or secrets.

For Event Log show the requesting digest, organization, `events` version, all currently enabled sources, any capture gaps, future sources and the full channel and level set. Require separate, initially unchecked administrator consent for the [organization journal](organization-journal.md). Event Log can be installed without Notes. For Notes the incoming source is the core and the event is `InvitationAcceptedEvent`. The dependency on the extension cannot install it or confer socket rights.

## Intervention

| Surface | Authority | Observable behavior |
| --- | --- | --- |
| `GET /api/v1/organizations/{code}/plugins/events/status` | Current administrator of the addressed organization | For that organization only, show subscriber, depth, oldest pending age, blocked position, event name and identity, attempted count, next attempt, last safe failure and alarms. Include grant status and current coverage gaps for this organization. A healthy empty queue differs from unavailable delivery. |
| `GET /api/v1/events/status` | Signed-in operator on the installation allowlist | Read-only Plugins diagnostics at `/events`, including cross-organization queues, core and plugin process backlogs and the latest 50 refusal ids, writers, times and reasons. Exclude message bodies, titles and secrets. Restrict the operator view independently of organization administration. |
| `POST /api/v1/plugins/events/journal/grant` | Addressed organization's current administrator in a writable tab | Require explicit confirmation of the preview, organization code, installation and exact release digest. Recheck the plan on activation. Cancel or refuse a stale plan without changing access. |
| `POST /api/v1/plugins/events/journal/check` | Journal backend with a core-issued read or delivery proof | Recheck the current generation, installation, release, addressed organization and authenticated scope on every request. |
| `POST /api/v1/plugins/events/journal/revoke` | Same organization and administrator checks | Identify the active grant generation. End the period, access and outstanding deliveries under the lifecycle guard. After commit, [notify the organization's tabs](organization-journal.md#revoking-access-in-open-tabs) through the existing presence mechanism. A stale target gives 409. |
| `POST /api/v1/plugins/events/skip` | Current administrator of the addressed organization with a writable tab | Require `code`, `subscriber`, `position` and `event_id`. Confirm the displayed head, recheck authority and lock the same failing head. A stale or resolved target gives 409 with no movement. A valid request resolves exactly one position without a call to the subscriber. Success confirms that further attempts have stopped. The outcome of an earlier attempt may still be unknown. |

Use the existing authenticated browser session and the organization's write coordinator, including the Follow restriction. A read-only operator has no skip right. A platform account that also administers an organization must act through that organization's authority. Display the organization, plugin, position and event id. Label the action “Skip further delivery attempts”. Before confirmation, show “The queue will continue. An attempt already sent may still finish. Changes already made will remain.” Provide Cancel. Cancelling sends no request. Return a sanitized outcome, refresh the visible queue and write one typed `Channel.compliance` event with actor, organization, subscriber, position and event id. Persist the skip fact atomically with progress. Keep this administrative evidence independent of the delivery path it diagnoses.

Provide a separate operator entry within the core for accounts outside the organization's Plugins role. No client-side toggle, route parameter or plugin role unlocks it. The ordinary installation without delivery shows extension availability and existing plugin capabilities without calling a missing worker.

## Event Log page

- One root entry `Event Log` for `administrator`, using a production tree icon, one page at `/w/<code>/event_log/` and no editing actions. The plugin backend independently verifies the current grant, authenticated administrator and the addressed organization on every read, including history and direct links. Refusals disclose neither counts nor titles.
- Fetch only saved entries via `GET /p/event_log/api/{organization}/entries`. Return `id`, `position`, `written_at`, `saved_at`, `writer`, `event`, `channel`, `level` and nullable `fields` containing the plugin object. Use a decreasing position and an earlier-page cursor bound to organization, grant and moment. Read intervals at `at` for history.
- Show the local time, source, event and compact summary. In row details show all supplied fields by name, including unknown keys, nested objects, arrays, nulls and false values. Use literal text. Never render event markup or infer an actor.
- Use the [standard scale and the journal's activity bars](organization-journal.md#one-native-history). Keep the list and bars on the same authorized watermark. On access loss, close the panel in all affected views including Follow. Discard cached history and ignore late responses from the old view.
- Use the shared page, canvas, loading, empty and error components. Show “Waiting for the first organization event” for an empty result. Identify uncovered writers even when the list is empty. A failed read offers Retry. Preserve the selected moment on retry. Use standard navigation, keyboard access, focus, narrow-screen behavior and the existing authorized Follow contract.
- At Now reread after the subscriber's watermark advances. Measure the five-second target from the Event Log commit. A historical page stays fixed until the reader changes its moment. Reopening or going back to Now preserves original title values. No queue access, user configuration, search, export, replay or audit administration.
