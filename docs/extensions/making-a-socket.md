# Making a socket in the core

## The production catalog

Maxitor 4.22.0 shipped an empty production catalog. Maxitor 4.23.0 added three capacity-one sockets reserved for the `events` extension. The [catalog](../../packages/maxitor/maxitor-core/maxitor/core/extension-sockets.yaml) grants `accept`, `inspect`, `skip` and `report` on `events-accept`, `enabled-plugins` and `version-events` on `core-reads` and `deliver` on `worker`. The [operator profile](events/setup.md#approve-the-extension) authorizes the exact requested set. A core with no extension installed still advertises the available sockets.

## The test socket

[Documentation](../README.md) · [Writing an extension](tutorial/index.md) · [Socket list](../plugins/concept.md#core-extensions-and-sockets)

A socket is a private operation the core offers to named extensions. Start with the caller and the smallest answer it needs. This walkthrough follows `probe-read` from its catalog entry to its refusal tests. The ordinary Maxitor build declares [three events sockets](events/index.md#approve-the-extension). The [test builder](../../packages/maxitor/maxitor-core/tests/extension_host/build_host.py) adds the example only to isolated wheels.

## 1. Name the need

On startup, `probe` records the version of the running core in its own history. It needs one short read. It has no reason to select a user, pass a URL, query the platform schema, or receive the rest of the passport. If a future extension needs a different operation, review that contract as a core change.

## 2. Define the typed contract

Put a data-only entry in `maxitor/core/extension-sockets.yaml` in the target build. The matching [registration](../../packages/maxitor/maxitor-core/tests/extension_host/private_read.py) maps the right to a fixed dispatcher. The [registry check](../../packages/maxitor/maxitor-core/maxitor/core/extensions/registered_socket.py) compares the catalog and handlers in both directions. Extend its type checks deliberately for a new operation.

```yaml
format: 1
sockets:
  probe-read:
    purpose: Read the running version for the stand observation
    consumers: [probe]
    capacity: 1
    rights: [version]
```

| Part | Contract |
| --- | --- |
| [DispatchVersionAction](../../packages/maxitor/maxitor-core/tests/extension_host/dispatch_version_action.py) | Empty `DispatchParams`. Declare `@depends(PrivateReadAction, mode=UseCase.include, …)` with exactly one included read. |
| [PrivateReadAction](../../packages/maxitor/maxitor-core/tests/extension_host/private_read_action.py) | Empty `ReadParams`. Return `VersionResult` with one required nonempty string from `core_passport()["version"]`. |
| [Public Python interface](../../packages/maxitor/maxitor-core/maxitor/core/extension_api/__init__.py) | `await binding.sockets["probe-read"].read_version()` returns an immutable `Version`. A 4.22.0 build returns `version="4.22.0"`. |
| [ExtensionRefusedEvent](../../packages/maxitor/maxitor-core/maxitor/core/extensions/extension_refused_event.py) | Record `stage`, `extension_id`, `socket` and `reason` only. No request values or secret settings. The read publishes no success event. |

## 3. Decide who may connect and what they may do

The passport and the administrator's profile each declare `sockets: {probe-read: [version]}` for `probe`. Author review checks the request against the chosen build. Setup checks the entire selection against the profile. Startup repeats that decision using the selected lock. Approving a right that the extension never requested gives it no extra operation.

A free slot cannot admit an unlisted caller. To test sharing, add `probe_peer` to the eligible consumers **in test data only**. Give it `probe-read: {}` in both declarations. This asks for a connection with no read right.

| Capacity with two eligible claimants | Decision in either input order |
| --- | --- |
| 1 | Refuse both, naming the socket and both claimants. No first winner. |
| 2 | Connect both. Only `probe` can read the version. |

## 4. Keep authority in the core

Mark both actions with `@private_action` and `@check_roles(CoreExtensionRole)` on their concrete classes. In the [dispatcher](../../packages/maxitor/maxitor-core/maxitor/core/extensions/dispatch.py), check the live handle, exact arguments and grant. Create a fresh internal context for this identity. Call the declared child through `run_private(self, box)`, which uses `box.run` with freshly constructed empty parameters. Check the handle again after awaiting the result and reject any unexpected fields or type.

Keep the role out of both token registries and issuers. Never pass the caller's context, action state, parameters or connection across the socket. Exclude these actions from `FastApiAdapter` and OpenAPI. A future network operation must be a separate ordinary core action with its own role check. Review extension code as trusted in-process code.

### Long-running work

A socket that assigns background work must run it in its own supervised service under `maxitor-core worker <id>`. Restart it after a crash and with every core upgrade. Stall and terminate it in tests while verifying the site stays responsive. [#95](https://github.com/bystrovmaxim/gnomon/issues/95) will supply the first worker. This example neither starts a worker nor provides that command.

## 5. Specify each refusal

Reject an invalid selection before staging or importing code. An unsuccessful startup binding prevents readiness. A denied read raises `PermissionError`. An extension may catch a refusal it expects. Other failures must reach the host. Close bindings in reverse order and invalidate their handles on shutdown.

## 6. Prove the boundary

| Fault | Expected result and executable check |
| --- | --- |
| Missing socket, changed consumer or capacity, unregistered handler | Reject the incompatible build or claimant in [packaged checks](../../packages/maxitor/maxitor-core/tests/test_extension_host.py) and [grant checks](../../packages/maxitor/maxitor-core/tests/test_extension_grants.py). |
| Missing approval, excess claimants, connection without the right | Refuse the selection or the individual read. Check both orders at both stages with [the capacity cases](../../packages/maxitor/maxitor-core/tests/extension_host/capacity.py). |
| Account, service or unauthorized internal caller | Deny access even with the internal role name in a token. Check for routes and schemas in [authority tests](../../packages/maxitor/maxitor-core/tests/test_extension_authority.py). |
| Extra argument, malformed result, foreign or expired handle | Refuse the call in [dispatch tests](../../packages/maxitor/maxitor-core/tests/test_extension_dispatch.py). Retrying with an old handle after reconnection must fail. |
| Failed binding or access outside the private schema | Verify readiness and data isolation on the [stand](../../specs/090-core-extensions/quickstart.md#prove-the-refusals). |

## 7. Publish one consistent description

Update the [socket list](../plugins/concept.md#core-extensions-and-sockets), the [author example](tutorial/index.md) and this diagram together. Build both the ordinary and test wheels at the same version. Check that the example is unavailable on the ordinary build.

```mermaid
flowchart LR
    P["probe.bind"] -->|"probe-read · version · capacity 1"| D["DispatchVersionAction"]
    D -->|"box.run · CoreExtensionRole"| A["PrivateReadAction"]
    A -->|"VersionResult"| D
    D -->|"Version(version)"| P
    P --> R["RecordObservationAction"]
    R -->|"ext_probe login"| DB[("ext_probe.observations")]
```

## 8. Version the contract

Adding a production socket raises the core **minor** version. Changing a socket or removing one raises the **major** version. Treat changes in eligible consumers, simultaneous capacity, rights, types or semantics as contract changes. Preserve the old release as a compatibility target and document the migration.
