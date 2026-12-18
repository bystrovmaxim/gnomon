# Contract · Availability, delegated calls and page access

[State table](../data-model.md#derived-state-for-one-organization) · [Lifecycle](marketplace.md#confirmation-and-activation) · [FR-008 through FR-013](../spec.md#functional-requirements)

These are planned interfaces. Use typed AOA actions and generated transport schemas. The existing [gateway](../../../packages/maxitor/maxitor-core/web/proxy.ts) and [server](../../../packages/maxitor/maxitor-core/maxitor/core/server.py) remain the boundaries.

## Discovery by a running plugin

Expose a backend SDK operation `availability(provider_id)` on the current request's gateway client. It uses the trusted gateway origin, the caller's original plugin token and organization. The caller chooses a declared provider ID only. For a consumer with one declared attachment, the proposed `POST /api/v1/gateway/availability` request and result look like this.

```json
{"organization":"atlas","provider_id":"org.example.inventory"}
```

```json
{"available":true,"attachments":{"inventory-summary":false}}
```

The caller sends its bearer without browser cookies. Derive the consumer from the verified audience. Keys are the consumer's own attachment IDs. With no attachment, return an empty map. An unavailable connection returns false for the connection and every declared attachment. Absent, disabled, incompatible and unapproved providers give exactly the same status and body for the same declaration. No grants, reasons, versions, addresses, installed inventory or other organizations are returned. An undeclared ID always gets the same generic refusal irrespective of its existence.

Check the caller and its organization before disclosure. Exclude delegated, event, worker and foreign credentials. An invalid or expired caller must authenticate again. A transport failure is retryable. Availability describes the configured relationship at the time of the check. It grants no right to a user, item or future request. Use private, uncached responses.

## One decision, different audiences

`ResolvePluginConnectionsAction` evaluates a typed snapshot and an optional candidate change. Its ordered aspects bind full identities, evaluate required and optional eligibility, reject active cycles and resolve attachments. Its internal result includes reasons. Entry actions obtain the snapshot in the caller's transaction, invoke the decision through `@depends` and `box`, then return only the projection appropriate to the caller. The runtime SDK never receives the administrative result, even when acting for an administrator.

| Caller | Result |
| --- | --- |
| Installer, compatibility review | Blocking prerequisites and effective activation outcome. No access to private grant contents. |
| Administrator reviewing a change | Visible before and after effects, affected pages, reasons and required approvals. |
| Running consumer | Availability only for its own declared relationships and attachments. |
| Organization frame | Permitted nodes, effective direct owners and their permitted destinations. |
| Gateway | A per-request allow, deny or temporary failure. Only the trusted proxy receives the selected address and provider bearer. |

## Request flow

1. A plugin backend sends its own current bearer to `MAXITOR_GATEWAY_URL/p/<provider-name>/api/<organization>/<path>`. Use the runner-supplied origin and a declared name. Do not forward cookies, expose credentials to a browser or accept client-selected upstream addresses. Browser session traffic remains subject to the existing origin and tab checks.
2. The proxy calls the existing internal `POST /api/v1/gateway/exchange` with the signed caller, destination, organization and kind. Derive the write flag from the actual request method. Preserve the normalized destination and request scope. Keep `/pass` and `/exchange` inaccessible from outside. Never retry a protected decision without scope or tab fields after a validation error.
3. Verify the issuer, signature, expiry, audience, signed origin, organization and current installation before looking up an address. Only an original caller can delegate. Match the exact direct edge to the selected target by both identity and short name. An exchange credential cannot start another exchange. Reject journal delegation and event identities. No multi-hop authority.
4. Check current active membership and current roles on reads and writes. Never elevate roles from the incoming token. A service identity stays bound to its own enabled release and existing service permissions. Preserve actor, session, organization, filtered roles, tab and revision. For user mutations require current write authority. Retain the provider's own AOA role and object checks and existing Follow checks immediately before mutation.
5. Resolve the running process last. A permitted call to a stopped target returns the existing retryable `502 not_running`. Never try a different release, organization, plugin or table. Invalid authentication gives generic 401, a forbidden write follows existing 403 handling and an inaccessible target gives the existing non-disclosing refusal. An unavailable dependency is never a reason to fall back to direct storage.

## Revocation and replay

- Keep the existing EdDSA issuer and JWKS. Limit a delegated bearer to the original expiry and at most 60 seconds. Separate original, delegated and existing specialized credentials. Preserve registered role filtering. Never encode trusted internal roles.
- At issuance use opaque signed bindings for the caller's exact selected installation period, membership period when applicable and relevant grant generations. For delegation bind the direct connection to both selected periods, organization, intended recipient, request scope and write intent. Use the open history identities at full precision. A previous caller credential must not regain delegation after a provider returns. Bind the caller's eligible direct periods at issue and compare on exchange. Require a fresh caller credential on a stale binding. Keep those bindings opaque to the SDK.
- Recheck at the gateway on every call. A provider that only checks signature and expiry could still accept a replay at its private backend. For delegated backend traffic install a common admission adapter in the [runner's backend image](../../../packages/maxitor/maxitor-core/maxitor/core/plugins/plugin_processes.py) before the original application factory handles the request. Bind its destination to the reviewed image. An internal verification action exposed through the configured gateway at `POST /api/v1/gateway/delegation/check` validates the signed proof against the actual provider, release, organization, route and method and rechecks current authority. Return only acceptance or a generic refusal. An unreachable verifier stops dispatch with a retryable error. Do not log or return the proof.
- Keep the adapter independent of the provider's SDK version. Include its revision in image reuse and replace obsolete instances before enabling optional delegation. Reject unscoped legacy delegation at cutover. Preserve ordinary first-party, event delivery, journal and host read paths with their own checks. No change to the provider's wheel. Verify refusal at both the gateway and the protected backend with credentials captured before disable, re-enable, role loss and release replacement.
- Treat a session ID as a correlator only. Reuse existing membership, approval and tab authorities. Limit the additional backend verification to delegated traffic. No polling, subscriber or global session registry.

## Page access

Use `CheckPluginPageAction` for the shell and gateway. Input is the organization, normalized owner-relative destination, actor and the applicable trusted source context. The result is allowed, unavailable or retryable. Pass the intended page through the private `/pass` and `/exchange` flows for frontend requests. Keep static assets separate from page routes.

**Cross-plugin opens.** Before changing the URL, the host verifies the message origin and exact live frame window. It calls a shell server action for the private `POST /api/v1/gateway/panel-open` with the session, organization, tab binding, view sequence, tab revision, expected source path and requested destination. The host supplies the source path from the mounted frame. Keep this route private alongside `/pass` and `/exchange`.

1. `OpenPluginPageAction` validates the authenticated account, session and organization against the existing live [tab binding](../../../packages/maxitor/maxitor-core/maxitor/core/presence/registry.py). Read the page accepted by [ReadPresenceAction](../../../packages/maxitor/maxitor-core/maxitor/core/presence/actions/read_presence_action.py) and current channel view. Derive the source owner from that page. Use the supplied source path only to detect a mismatch. Reject a forged or detached context. If the current page is still being registered, defer navigation and let the user retry.
2. Through `@depends` and `box` check the current source page, direct connection and destination item with `CheckPluginPageAction`. Retain existing panel and Follow restrictions. Recheck the binding, source selection, view, revision and authority after any list reads. Return only the decision. No token, process address or navigation grant leaves the server.
3. Navigate only on success for the same mounted frame and view. Discard late results and never turn a refused message into ordinary navigation. The subsequent page and API requests check access again. A direct member link does not require an initiating plugin. Keep the existing presence protocol and room behavior.

Use the same server decision on direct links, frame navigation, same-owner navigation, cross-owner `panel.open` and protected page requests. Reuse the role-filtered organization tree and [current instance checks](../../../packages/maxitor/maxitor-core/maxitor/core/presence/page_access.py). Resolve caller from the trusted active frame. Recheck direct permission separately from ordinary member navigation. Match normalized owner, path, inherited keys and every relevant current list ancestor. Follow pagination to an exact key. Historical viewing cannot restore access. Preserve the existing worker and static asset rules. A successful route check never replaces authorization of a data request.

For a missing attachment or revoked page, refuse the page itself, including its old links. Keep the authorized API independently usable. Bind protected contextual reads to the declared attachment and current item. The consumer must enforce this on its backend even when called without the panel. Distinguish these reads from calls used by an independent page.

The first authoritative page denial or refreshed tree that removes the open page clears its content and comparison frames, stale titles, selections and history controls. Show the standard missing-page state with a way back to the organization root. Ignore late responses for a previous page or selection. For a definitive denial of the open page, use an additive `panel.pageUnavailable` notification with the current owner-relative path and item scope. The host verifies the frame window, origin and current page, then refreshes authoritative page access before displaying the result. Clear denied content immediately and discard stale responses. Older panels retain tree-refresh and server checks. Never treat an unrelated failed request, an incomplete list or a temporary outage as conclusive revocation. Show Retry for temporary failures. No new broadcast or room behavior.
