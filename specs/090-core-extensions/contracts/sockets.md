# Core socket and author contract

[Plan](../plan.md) · [Files](files.md) · [Activation](deployment.md)

## The example socket

The main test host adds one private read so the operator can compare the actual runtime version with the public core passport. The test extension records the answer as an observation. A successful call produces the running version, for example `{"version":"4.22.0"}` on a 4.22.0 host. No organization, token, connection, request or other passport field crosses this boundary.

| Contract item | Test host |
| --- | --- |
| Name and consumer | `probe-read` permits `probe`. Capacity 1. A free socket does not admit an unlisted identifier. |
| Request | `version` in the passport and the administrator's approval. No arguments. |
| Result | Immutable result with one required field, `version`. Reject missing or additional fields. |
| Core action | Private version read with empty typed parameters, an explicit extension marker and `@check_roles(CoreExtensionRole)`. No adapter registration. |
| Extension action | Record the observed version with the extension's own resource after activation of the binding. Never include the test secret. |
| Failure | A malformed answer, missing authority or unauthorized operation fails the call. A failed startup binding prevents readiness. |
| Events | Use the core's typed events for refusals, naming the stage, socket and identity where available. Do not emit input values. No delivery subscription. |

## Catalog example

The core build supplies `maxitor/core/extension-sockets.yaml` alongside the core passport. The target version comes from the distribution metadata. The fixture below sets a single allowed identity. The ordinary #127 build has an empty `sockets` map.

```yaml
format: 1
sockets:
  probe-read:
    purpose: Read the running version for the stand observation
    consumers: [probe]
    capacity: 1
    rights: [version]
```

Require unique names, nonempty consumer lists, positive integer capacities and distinct rights. The registered action owns the input and output types. The data-only catalog carries no handler import paths. Changing a test policy input never changes a production grant.

## Update approval test

Build this variant in a separate test directory. Use the same socket `probe-read`, consumer `probe` and capacity 1. Only this catalog and its matching handlers support `rights: [version, sdk]`. Pin the same host manifest for every step. The ordinary build still has no test socket and the main stand keeps the [catalog with only `version`](#catalog-example).

The additional right `sdk` permits a separate private read, `read_sdk()`. It takes no arguments and returns a single field with the integer SDK major from the [core passport](../../../packages/maxitor/maxitor-core/maxitor/core/actions/passport.py), for example `{"sdk":1}`. Apply the same binding, role and result checks as for `read_version()`. Keep the version result unchanged. Expose no new HTTP route and store no SDK value in the observation.

| Probe release | Passport requests | Profile approves | Result |
| --- | --- | --- | --- |
| 1.0.0 | `[version]` | `[version]` | Install and start. The version read succeeds and the SDK read is denied. |
| 1.1.0 test update | `[version, sdk]` | `[version]` | Author review succeeds. Setup refuses the missing approval. The selected 1.0.0 release retains its original access. |
| Same 1.1.0 wheel | `[version, sdk]` | `[version, sdk]` | Setup succeeds. After restart both reads succeed under the new binding. |

Use the [isolated approval walkthrough](../quickstart.md#verify-update-approval) for these checks. Keep the main 1.1.0 wheel and tutorial unchanged.

## Two consumers at setup and startup

Use two in-memory copies of the test catalog. Both list `probe` and `probe_peer` as eligible for `probe-read` and offer only `version`. Change only `capacity` between copies. The main host and the isolated approval host still permit only `probe` at capacity one.

| Identity | Passport request | Approval for that identity | Allowed at capacity two |
| --- | --- | --- | --- |
| `probe` | `probe-read: [version]` | `probe-read: [version]` | Connect and read the version |
| `probe_peer` | `probe-read: {}` | `probe-read: {}` | Connect only |

The empty map explicitly requests a [connection without a read](files.md#package-and-passport). Both identities count toward capacity. At capacity one, reject the whole set for exceeding the limit and name the socket and both identities in stable order. At capacity two, preserve exactly the grants above in either order.

In the test process, supply the in-memory catalog and decoded requests where the stage reads verified package data. Setup reads approvals from the test profile. Startup reads them from the test lock. Exercise the actual stage checks and their shared decision. Stop at the decision before staging or importing anything. Keep `probe_peer` in test data only. No package, schema, runtime binding or production catalog override is needed for it.

## Contract owners

1. **Core maintainer.** Supply an immutable catalog for the exact distribution. Each entry declares its name, purpose, permitted extension identifiers, simultaneous capacity, rights, typed inputs and results, limits, events and refusal behavior. Bind each operation to a concrete action in the owning core. Compare the shipped catalog with the registered contracts in release tests. Never accept host authorization policy from an extension wheel or profile.
2. **Extension author.** Import only public types from `maxitor.core.extension_api`. The distribution entry point `bind` receives a host-created binding for that identity. It exposes only approved typed capabilities and that extension's declared settings and resource access. The public `bind(binding)` contract returns an asynchronous context manager. Its entry connects the extension and its exit releases its resources. The main example uses its bound version read once on entry. Do not start work at module import. Do not accept a caller-supplied identity, socket name or action class to select arbitrary core work.
3. **Platform administrator.** Approve each identity's sockets and rights in the complete profile. Review the package digest and the passport independently. Approving an identifier outside the core's list cannot add a consumer.

For each request, check the target version, socket existence, allowed identity, explicit connection approval and rights. Require all requested rights to be present in both the contract and that identity's approval. Count distinct claimants across the entire set. Reject excess claims as a group, with deterministic diagnostics. Issue per-identity bindings carrying only requested rights. An unused permission in a profile cannot be invoked.

## Invocation and authority

- Implement the public surface as inert typed contracts. It can load without importing server, installer, storage or concrete role classes. A bound read such as `read_version()` is a fixed operation. No extension sees the host's `ToolsBox`, raw resource, calling action's `params`, `state` or context.
- The host validates the current binding and grant on each call and enforces limits itself. Use a new core-owned AOA context carrying `CoreExtensionRole`. An internal dispatch action declares the permitted private read with `@depends` and calls it through `box.run` with newly constructed parameters. Check the role again in the called action. Grant validation and role validation are independent.
- Keep the role out of `ROLE_REGISTRY`, plugin role mapping and token issuance. Keep private reads out of `FastApiAdapter`, route discovery and public schemas. The guest-accessible core passport remains unchanged apart from the advertised plugin formats. A future public operation must be a separate ordinary core action with its own role check.
- Build the web adapter with its original route set. After verified extension imports create an isolated execution machine for the new actions with explicit connections and declared context providers. Avoid a mutable module-level registry. Separate graph exports run in fresh interpreters and use deterministic package discovery. The core exporter never loads extension packages. The probe exporter never imports the private host.
- Test missing authority, denied reads, incorrect parameters and results, concurrent claims, stale handles, cross-identity leakage and access through the extension resource. Exercise an unlisted claimant on a free socket separately from the [two eligible consumers](#two-consumers-at-setup-and-startup).

## Tokens with an internal role name

Under [rule 57](../../../.specify/memory/constitution.md#authentication), test each recipient with an otherwise valid token containing the registered role below and the name of `CoreExtensionRole`. Use test credentials and the recipient's normal authenticator. Verify that both production issuers omit the internal role and both registries exclude it.

| Recipient | Registry | Registered name | Exact authenticated roles |
| --- | --- | --- | --- |
| Core session | [`ROLE_REGISTRY`](../../../packages/maxitor/maxitor-core/maxitor/core/roles.py) | `account` | `AccountRole` only |
| Plugin receiving a service token | [`CORE_ROLES`](../../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/roles.py) | `service` | `ServiceRole` only |

Require successful authentication and the same identity and registered role as the corresponding token without the internal name. Each resulting context must fail the private read. Repeat that read with the same valid binding and inputs in a core-created context carrying the internal role and require success. Rejecting the entire token, dropping the registered role or granting any internal authority fails the test.

## Delivery and versioning

Document every socket with its named need, typed contract, permissions, authority and isolation, refusals, test extension and negative cases, tutorial entry and diagram, and version impact. Adding a production socket raises the core minor version. Changing or removing its contract raises the major version. Tests must flag a change of permitted consumers or capacity as a contract change.

The operator guide must distinguish a short internal call from a background job. A future worker socket runs its job under `maxitor-core worker <id>` as its own supervised service. It restarts on failure and on core upgrade. The owning issue must show that a stall or crash leaves the web process responsive. [#95](https://github.com/bystrovmaxim/gnomon/issues/95) supplies that service and the production sockets `events-accept`, `core-reads` and `worker`. The test host in #127 exposes none of them.
