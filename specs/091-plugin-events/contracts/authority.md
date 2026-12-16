# Extension sockets and authority

[Plan](../plan.md) · [Socket authoring rules](../../../docs/extensions/making-a-socket.md) · [Delivery](delivery.md) · [Operations](operations.md)

## Installation and startup

Version 1.1.0 declares the three sockets below. The approved binding supplies typed intake and inspection actions. The core provides private reads scoped to one organization and verified releases. The worker, skip and report rights reserve the operations scheduled for phases 5 and 6. Each line expresses the full requested rights for that socket. The build owns the eligible identities and capacity.

```yaml
sockets:
  events-accept: [accept, inspect, skip, report]
  core-reads: [version-events, enabled-plugins]
  worker: [deliver]
```

| Socket | Consumers and capacity | Fixed operation |
| --- | --- | --- |
| `events-accept` | `events` only, one binding | Submit events, inspect queue state or compatibility, skip an authorized head and record writer health through distinct typed core actions. |
| `core-reads` | `events` only, one binding | Read release declarations and organization eligibility. Both operations stay private. |
| `worker` | `events` only, one binding | Run delivery and cleanup in the supervised worker process. No browser or plugin can initiate worker execution. |

Use the [#127 profile and lock](../../090-core-extensions/contracts/files.md), exact wheels, secret transfer and private migration ledger. Add the three definitions to the ordinary build's `extension-sockets.yaml`. Retain the isolated `probe-read` fixtures alongside the ordinary definitions in test builds. Validate catalog and implementations in both directions. Refuse missing, excess, unapproved or conflicting rights during setup and at startup. A plugin dependency grants no socket access.

Extend the public `maxitor.core.extension_api` with typed operations. Preserve the old `Socket.read_version` and single-resource binding. For the new binding, declare a finite set of extension resource actions, each with its own immutable request/result and one extension-owned storage. The core validates each declaration and creates the corresponding scoped callable. No input can choose a class, arbitrary address, query or connection. Keep `events` imports within the public core surface.

In `server.py`, register fixed authenticated façades with application-local resources. Connect the verified handlers only after successful activation and migrations. Withdraw them before closing the binding. The container has no global mutable dispatch state. An unselected installation exposes no working delivery operations, starts no event sender or delivery worker and keeps existing plugins operational. A selected release that fails verification prevents readiness as in #127.

## Core reads

| Approved right | Typed request | Limited answer |
| --- | --- | --- |
| `version-events` | Declared writer or subscriber identity and exact release, or the core's selected release | Verified sends, field contracts, subscriptions, allowed receiver paths, envelope contracts, journal mode and typed capture coverage for that version. No general graph traversal. |
| `enabled-plugins` | Organization identity or validated address code and the authenticated writer (`core` or a plugin). Reject caller-supplied subscriber ids. | Canonical organization identity and address, verified writer version and its continuous enablement start for a plugin. For each ordinary candidate, return the installation, active version and continuous enablement start. Return the journal decision separately. On approval include its installation, active version, enablement start, grant generation and continuous grant start. |

Under the shared lifecycle guard, the core looks up enabled installations in this organization whose active version has a reviewed subscription naming this writer. Return each installation once even if it has overlapping or wildcard subscriptions. Exclude unrelated, indirect and disabled plugins. Check the journal grant even if the candidate list or the public offer list is empty. A denial reveals no journal target.

The extension uses `version-events` for the exact releases and applies the [routing rules](delivery.md) itself. Keep the registry solely in the core. Resolve the backend inside the core only for an authorized delivery. Return no person, process key or user session.

Use a fixed dispatcher and a declared private child action for each read. Recheck the exact input, live handle, identity, grant and result, including after awaits. Use a fresh internal context for `CoreExtensionRole`. Exclude the role from all token registries. Exclude the reads from routes and public schemas. Register no direct extension login grants to the registry. A malformed, stale or unauthorized request is rejected. A failed availability check is retryable and cannot be treated as an empty eligible set.

For the [organization journal](organization-journal.md), only the core can approve or withdraw a grant for an authenticated administrator in the organization's writable tab. Keep operator diagnostics read-only. Check the grant and release under the lifecycle guard at acceptance and before dispatch. Bind journal dispatch to the grant generation. Issue a fresh authorization for each protected page, list and history request, validating both the current administrator and the grant. Deny stale proofs, including delivery tokens left over from a prior grant. Use [organization permission invalidation](organization-journal.md#revoking-access-in-open-tabs) after the withdrawal commits. Server denial takes effect independently of notification delivery. No permission to query other writers or the registry is transferred to Event Log.

## Worker boundary

Add `maxitor-core worker events` to `maxitor/core/launch.py` through the pinned bootstrap. Supervise it independently and restart it on crash and core upgrade. The web process owns activation. The worker verifies the active generation, approved lock, matching ledger and ready contract before claiming work. It never runs setup, competes for migrations or loads the web signing settings. Use the selected extension's runtime configuration, the worker's own credential and restricted core read operations. On generation change stop claiming, release outstanding locks and rebind on restart.

Resolve the internal endpoint from the current `plugin_process.address` under the lifecycle guard. The core host resolves this endpoint for the worker. No caller-supplied network target and no forwarding through the external gateway. A missing process is a retry. A disabled subscription ends according to its [enablement period](../data-model.md#changing-the-active-version).

## Issuance and verification

Keep the existing browser session and organization-scoped service flow. Register each new authentication role only with its relevant verifier. Short-lived service credentials are EdDSA tokens with `iss=maxitor`, `sid`, `iat`, `exp`, exact `aud` and a lifetime of at most 60 seconds. The web issuer alone holds the private key. Recipients validate against the core JWKS. Never put a key, bearer value or raw refusal input into logs, graphs or examples.

| Path and caller | Request and decision | Result |
| --- | --- | --- |
| `POST /api/v1/gateway/service-token` from a plugin | Preserve the existing organization request. A distinct request with `aud=maxitor` and a version service key selects a writer identity. Reject ambiguous combinations. | `sub` is the verified plugin id with a signed release identity, `roles=[service]`, `aud=maxitor`, no organization. Each submitted record supplies its own organization. |
| Same issuer from installer, runner or events worker | Each service has a separate key in its protected process settings. Web synchronizes the operator-provided SHA-256 verifiers in `platform.event_service_keys` and checks revocation at issuance and on submission. Web verifies its own process key. | `sub=core`, verified source process, `roles=[service]`, `aud=maxitor`, no organization. No process may claim another's identity. |
| `POST /api/v1/events/delivery-token` from worker | Verify the worker key specifically, recipient installation, exact active version and organization. Revalidate eligibility on dispatch. | `sub=core:events`, `aud=<subscriber id>`, signed recipient version, `org=<address code>`, immutable organization id and `roles=[events]`. Cache only within the exact subject, recipient, generation and organization until expiry. |
| Internal receiver of a plugin | Validate issuer, audience, exact recipient version, expiry, subject, authenticated `EventsRole`, organization code in the path and organization identity. Use `@check_roles` and the SDK access decision. | A single delivery with no user lookup, human identity, tab or membership check. Reject account, member, ordinary service, wrong-organization and wrong-version requests. |

The core's writer verifier accepts only the service flow, never a user session. Receiver roles are excluded from navigation and normal plugin role registries. Exchange passes only `member`, `administrator` and `service` after verifying the existing caller and dependency. Drop `events` and internal names, deny a request with no remaining eligible role and never elevate the caller. A forged internal role name alongside a registered role grants only the registered role.

Use the standard authentication coordinator for bearer checks. Map invalid authentication to a generic 401 and denied authenticated actions to 403 without leaking object existence. No public operation accepts a caller telling the core that a payload came from another writer. Test the web, installer, runner and worker processes with different credentials, including withdrawal of each.
