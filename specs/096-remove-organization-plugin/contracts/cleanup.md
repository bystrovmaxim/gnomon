# Managed cleanup contract

[Scope](../data-model.md#accepted-scope) · [Acceptance](admission.md#confirmation) · [Verification](../quickstart.md)

Only **maxitor-plugin-installer** can erase the accepted data. Use the existing machine, **InstallerRole**, and a declared storage connection running as **maxitor_installer**. The worker reads accepted installations from the registry. There is no public execute, cancel or resume endpoint.

## Physical inventory

1. Reconstruct the verified table set per release using the same reviewed package, schema reader, [deployment DDL](../../../packages/maxitor/maxitor-core/maxitor/core/plugins/ddl.py) and [SDK schema composition](../../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/plugin_schema.py) used at deployment. Include every organization-scoped application table, draft, current record and corresponding history table. Include injected event receipt tables and the deployed roles' organization rows in the [reference manifest](../../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/schema/reference-manifest.json). Include every physical table once, even if a release was selected twice.
2. Exclude unscoped dictionaries, shared resources, marketplace artifacts, the installation's core history, other installations, extension-owned queues, backup copies and external stores. Match the deployment to the reviewed store, role, schema, tables, columns, primary keys, indexes and actual foreign keys. A missing expected table, ambiguous extra copy, unsupported layout or changed target cannot count as empty. A verified release with no managed tables contributes zero.
3. For each distinct schema, sort by foreign keys from child to parent, including SDK tables. Place each physical history table immediately before its live counterpart where constraints permit, and clear the installation admission record last. Use deterministic tie-breaking by release and table name. Validate the entire order before acceptance. Reject an unresolvable cycle or an unrecognized dependency. Never disable constraints, truncate, cascade or drop a schema or login.
4. Require a usable organization-leading index for each lookup, including history, and verify foreign key checks do not scan other organizations. Use catalog-verified identifiers, quoted and schema-qualified, and bound values. Keep all SQL within storage. Test the actual access plans with a large unrelated tenant. Reject a layout that cannot support scoped access before accepting a removal.

## Discovery and ownership

| Setting or identity | Contract |
| --- | --- |
| Discovery | At installer startup and at 60-second intervals on a separate timer. Include every `removing` installation even when ordinary install polling is slow. Revisit after a temporary database outage. |
| Batch size | Installer setting `removal_batch_size`, integer greater than zero, default 1,000 physical records. |
| Pause | Installer setting `removal_pause_ms`, nonnegative integer, proposed default 50 ms. Sleep between nonempty batches after commit, without an organization lock or open transaction. |
| Worker claim | Nonblocking PostgreSQL session advisory lock on a namespaced key containing the canonical organization UUID and stable plugin UUID. Reuse the [session hold and release operations](../../../packages/maxitor/maxitor-core/maxitor/core/plugins/storage/plugins_storage.py). The reviewed installation UUID remains mandatory on every read and change. |

Use a bounded pool of workers separate from the [ordinary build loop](../../../packages/maxitor/tools/plugin-installer/maxitor/plugin_installer/loop.py). Visit candidates fairly. Skip a busy pair immediately. Pin one database session to the claim across commits, checks and pauses. A session loss ends the run. Always unlock before reuse or close the connection on cancellation or uncertain release. No reconnect may inherit ownership. A queued installation is re-read after claiming so an old candidate cannot act on a reinstall.

The installer context provides `removal_batch_size` and `removal_pause_ms` through declared provider keys. `RunPluginRemovalAction` declares both with `@context_requires`, reads `ContextView` and supplies the limit as a typed batch parameter. The graph exposes only the two names. Verify both directions between declared keys and nodes.

`RunPluginRemovalAction` controls transaction boundaries through its declared storage resource on the claimed session. It opens separate transactions for pickup, each batch and finalization. Included `RemovePluginBatchAction` and `CompletePluginRemovalAction` use the wrapper supplied through `box`. They return outcomes or propagate errors. Only the owner commits or rolls back. Publish only after success, with no transaction open. In a phase 2 test the harness acts as this owner.

With the claim held, verify the installation, scope and layout before starting a run. Record the first worker pickup and each real takeover as named operations in the existing installation version history, keeping the state `removing` and updating the change time. The author of the initial transition remains the requester. The first pickup is not a resumption. A new owner continuing a previously picked-up unfinished removal records a resumption. The operation has no cursor, processed count or heartbeat. One run keeps its claim until completion, interruption or a safe stop. A duplicate scan, blocked claim, retry within the run or poll of the list writes nothing.

## One batch

- Start one short transaction on the claimed session. Acquire the shared deployment guard, the organization's lifecycle guard and the organization change lock in the core order. Verify the exact installation is still removing and the authorized release, storage identity and layout still match. No cross-organization lock is held for the run.
- Choose the first remaining physical table in the accepted order. Use an organization-leading existence probe to skip empties. Choose at most N **complete primary keys** for that organization in index order with a limit, including every business key and the start time of a history row. Delete only that selection in the same statement with the same organization predicate and full key match. Check the actual affected count. Never page by offset or rely on row addresses, estimates or a last processed key.
- Commit at most one table's batch. An exception rolls back the batch. Release the organization lock at the transaction boundary. Pause before the next batch. A temporary outage leaves the installation inaccessible and eligible for the next scan. A changed scope stops work until the evidence is repaired. Never silently add, skip or infer ownership of a release.
- An in-memory next-table hint may avoid repeated empty probes within a run. On recovery start from the verified order and existing rows. Empty tables require no special checkpoint. A committed deletion cannot repeat. A rolled-back deletion is eligible again.

## Progress and completion

For each visible installation in the [private progress read](admission.md#private-inspection), verify membership and count the scoped rows with indexed organization predicates under a single consistent read snapshot. Sum physical records across the entire accepted set. Keep count work outside acceptance and delete transactions. Use a deadline and coalesce concurrent reads. An incomplete read, stale identity or timeout yields unavailable, never a partial number. A returned zero while `removing` is still awaiting final verification.

In a **separate final transaction** under the claim and the same guards, recheck the complete acceptance record, exact current installation, all release layouts and the absence of even one scoped record in every physical table. Use indexed existence probes. Earlier progress values cannot authorize completion. If a row remains, continue cleanup. If evidence is unavailable, stay in `removing`. Otherwise transition only that installation from `removing` to `removed`, preserving its historical requester and recording the completion time. A second finalizer observes a terminal row and does nothing. Only this commit frees the marketplace slot.

Reinstallation uses the existing marketplace checks and a new installation identity. Before opening access, verify an empty destination or its verified fresh SDK initialization. Issue fresh periods and grants under existing rules. A shared version, login, restored old browser tab or saved link is insufficient authority to access a new installation.

## Lifecycle facts

Define each event in its own class-named file. Declare the three business events on [PluginsDomain](../../../packages/maxitor/maxitor-core/maxitor/core/plugins/plugins_domain.py) and their producing actions, `RemovePluginAction` for start and `RunPluginRemovalAction` for resumption and completion. Publish via the existing AOA box after the corresponding commit. Use the core writer identity in both processes. Each fact carries the organization, installation, passport and the durable operation time. Identify the requesting administrator on start. Never log business rows, private link details, typed input, tokens or configuration secrets.

| Proposed event | Unique cause |
| --- | --- |
| `PluginRemovalStartedEvent` | The single accepted entry into `removing` by the administrator. |
| `PluginRemovalResumedEvent` | A verified takeover of an interrupted run. Distinguish different recoveries by the history operation time. |
| `PluginRemovedEvent` | The single verified transition to `removed`. |

History remains authoritative across a crash between commit and publication. Use the existing [event export](../../../packages/maxitor/maxitor-core/maxitor/core/plugins/event_graph.py) and delivery guarantees after intake. Verify one logical start and completion in registry history even with the extension offline, and separately verify typed publication and receipt when configured. Do not start a second removal to repair a missing notification.
