# Research · Optional plugin dependencies

**Baseline** `a1898307` · 2026-12-18 · [Clarified behavior](spec.md#clarifications)

These choices are based on the checked-out source. The [verification guide](quickstart.md) describes the checks still to run.

## 1. Naming a provider before installation

**Decision.** Add plugin passport 6 on SDK 2. Preserve passports 3–5 and navigation 3–4. Bind the expected short name of an optional provider to its full ID and release range.

**Rationale.** [Passport 5](../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/schemas/plugin-passport-5.schema.json) closes each dependency object. [Navigation](../../packages/maxitor/maxitor-core/maxitor/core/plugins/organization_tree.py) learns short names from enabled releases. A consumer installed first has no such mapping. [Public action compatibility](../../docs/plugins/concept.md#34-what-breaking-means) is a promise of the published release version. Event catalogs describe events only.

**Alternatives considered.** Deriving a short name from an ID suffix can select another publisher. Changing format 5 would alter an existing closed contract. A second HTTP manifest would require provider releases. Use the declared range and existing SDK, core, extension and authorization checks. Validate navigation separately.

## 2. Keeping the existing guarantees

**Decision.** Persist only optional declarations and their history alongside [extension requirements](../../packages/maxitor/maxitor-core/schema/plugins/README.md). Derive each connection from the selected releases through a shared decision. Evaluate both directions of a proposed change.

**Rationale.** [RequestInstallAction](../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/request_install_action.py) checks installed prerequisites. Enable requires active providers. [PluginsStorage](../../packages/maxitor/maxitor-core/maxitor/core/plugins/storage/plugins_storage.py) uses the same required rows for disablement and exchange. [Event inventory](../../packages/maxitor/maxitor-core/maxitor/core/plugins/event_inventory.py) and [delivery selection](../../packages/maxitor/maxitor-core/maxitor/core/plugins/storage/plugin_event_storage.py) also trust those rows. [The SDK](../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/compat.py) currently checks all edges for cycles.

**Alternatives considered.** Adding an optional flag to the legacy table makes every older reader a potential required dependency or event authorization bug. A second registry of active connections could outlive a grant. Separate declarations keep the legacy readers safe. Resolve active cycles before publishing a change.

## 3. Preserving the reviewed effect

**Decision.** Check the exact proposal at confirmation and again before activation. Use the existing history of the queued installation to detect relevant changes during the build.

**Rationale.** [Lifecycle admission](../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/admit_requirements.py) serializes organization changes. [Deployment](../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/deploy_and_install_action.py) can finish much later. [Existing tests](../../packages/maxitor/maxitor-core/tests/test_plugins_page.py) permit queueing with a disabled required dependency. [Controlled handover](../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/controlled_handover_action.py) has a separate installer transaction with a writer pause and delivery checks. [DeployStorage](../../packages/maxitor/maxitor-core/maxitor/core/plugins/storage/deploy_storage.py) protects populated destinations.

**Alternatives considered.** A lock held during the build would block administrators. Checking only at enqueue permits stale effects. A new marketplace offer leaves existing installations pinned. Test switches and returns using prepared stateless releases. General update UI, data rollback and physical removal remain separate.

## 4. Stale credentials

**Decision.** Send delegated requests through the existing gateway with the consumer's bearer. Bind authority to current installation periods and recheck on use. Give consumers only availability. Show detailed reasons to the administrator.

**Rationale.** [The proxy](../../packages/maxitor/maxitor-core/web/proxy.ts) hides the internal exchange endpoint. [The runner](../../packages/maxitor/maxitor-core/maxitor/core/plugins/plugin_processes.py) supplies the gateway URL and isolated networks. [Exchange](../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/exchange_token_action.py) checks current membership for writes and trusts carried roles on reads. [Tokens](../../packages/maxitor/maxitor-core/maxitor/core/plugins/plugin_tokens.py) can last a minute. The [tutorial](../../docs/plugins/tutorial/17-depending-on-another-plugin.md) tells authors to call the internal endpoint. Correct it together with the Core API guide.

**Alternatives considered.** Expiry alone leaves a replay window. Version equality misses reactivation of the same release. Checking only at exchange misses an already issued provider token. Bind the open periods, enforce one hop and check delegated calls at backend entry through a common runner adapter. Preserve the provider's own object and write checks.

## 5. Losing one page

**Decision.** Resolve each attachment separately. Validate declarations before pruning. Recheck routes and live instances on the server. Clear affected frames on definitive denial or a refreshed tree.

**Rationale.** [Tree construction](../../packages/maxitor/maxitor-core/maxitor/core/plugins/tree_builder.py) rejects absent external parents. [Page access](../../packages/maxitor/maxitor-core/maxitor/core/presence/page_access.py) already walks live instance lists but treats a failure like a denial. [Frame](../../packages/maxitor/maxitor-core/web/components/frame/Frame.tsx) and [Panel](../../packages/maxitor/maxitor-core/web/components/frame/Panel.tsx) support a missing-page state. [The marketplace](../../packages/maxitor/maxitor-core/web/components/PluginsPage.tsx) treats missing dependencies as blockers.

**Alternatives considered.** Hiding the menu alone leaves saved links usable. Dropping the entire connection breaks compatible API calls. Broadcasting to every tab is unnecessary. Reuse standard panel states, keep legitimate API calls and isolate the [local example](contracts/marketplace.md#local-demonstration).
