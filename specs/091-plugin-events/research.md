# Design decisions for plugin events

[Plan](plan.md) · [Specification](spec.md) · [Issue #95](https://github.com/bystrovmaxim/gnomon/issues/95)

The baseline is `a8c282dd`. The descriptions of current behavior below come from the repository. New formats, routes, settings and commands describe the proposed implementation. No stand measurements are claimed here.

## 1. Can a release prove its event contract offline?

**Decision.** Export a typed contract with each graph, package the evidence in each event-aware wheel and check it as data. Introduce additive graph version 2.1 and plugin passport 5. Use [core passport format 2](contracts/declarations.md#core-passport) exclusively. The existing [SDK reader](../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/core_target.py) accepts only format 1 and [CorePassport.of](../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/compat.py) discards event declarations. Replace the reader and preserve the offers across SDK and API checks. Keep historical schemas intact. Resolve direct dependencies against an explicit, reproducible release inventory.

**Rationale.** The [Notes graph](../../packages/maxitor-plugin-template/graph.json) already includes `Event`, `Field`, `domain_event` and `@emits`. The `title` field records requiredness and description but lacks its value type. [Graph 2.0](../../packages/open-gnomon-protocol/graph/2.0.json) closes event properties and its edge vocabulary. The [template wheel](../../packages/maxitor-plugin-template/pyproject.toml) omits the top-level graph. The [installer reader](../../packages/maxitor/maxitor-core/maxitor/core/plugins/wheel.py) checks files and action names. None of those alone can prove a handler accepts the published data.

**Alternatives.** Importing arbitrary wheels in the installer would execute code before admission. A private overlay only in the UI would hide subscriptions from graph consumers and compatibility checks. Editing 2.0 would change the meaning of archived graphs. Use the [graph and passport contract](contracts/declarations.md) and add coverage in graph-builder, graph readers and the release pipeline.

## 2. Where does the writer wait?

**Decision.** Give each sending process one SDK-owned journal and sender. Keep normal logging. Await a grouped disk flush in the event logger. Schedule network work separately. Use the same factory in the core and template. Generate UUIDv7 on Python 3.12 using a small SDK implementation of [RFC 9562 §5.7](https://www.rfc-editor.org/rfc/rfc9562.html#section-5.7) with tested timestamp, variant and version bits and fresh random bits. Sequence by record offset and acceptance order.

**Rationale.** At the pinned AOA revision, `logging/scoped_logger.py` passes a copy to `logging/log_coordinator.py`. The coordinator awaits its sinks while isolating exceptions. `runtime/action_product_machine.py` replaces default loggers when given an explicit list. `model/base_event.py` excludes system fields on ordinary serialization. Preserve the console explicitly, select fields deliberately and signal a failed append inside the logger. The [runner](../../packages/maxitor/maxitor-core/maxitor/core/plugins/plugin_processes.py) uses a read-only root and temporary scratch space. Only a private persistent mount can survive container replacement.

**Alternatives.** An in-memory buffer loses completed writes on process death. Calling the core during a user action couples the action to network outages. Changing AOA is unnecessary. A transactional outbox would require moving the existing logging point inside every business transaction, changing the guarantee in issue §1.7.

## 3. How does a process prove its authority?

**Decision.** Separate ordinary authenticated requests, internal core reads and worker deliveries. Bind a fixed operation for each approved socket. Preserve the existing test socket. Use distinct process keys and a dedicated token for one recipient and organization. Reserve platform diagnostics for explicitly configured operator accounts, with an empty list by default.

**Rationale.** [Socket](../../packages/maxitor/maxitor-core/maxitor/core/extension_api/socket.py) currently exposes one version read. [Activation](../../packages/maxitor/maxitor-core/maxitor/core/extensions/activate.py) needs to hand the approved operations to the application after startup. [Plugin tokens](../../packages/maxitor/maxitor-core/maxitor/core/plugins/plugin_tokens.py) require an organization. [Token exchange](../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/exchange_token_action.py) forwards roles. [Organization administration](../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/administrator.py) is scoped to one organization. A platform-wide role cannot be inferred from it.

**Alternatives.** Giving the worker the web signing key would let it issue unrelated identities. Putting private rights into user tokens conflicts with rule 57. A generic dispatch endpoint would expose the core's private calls. See [authority](contracts/authority.md).

## 4. How do we keep order and recover?

**Decision.** Keep accepted identities independently of daily queue contents. Serialize appends by queue and lock exactly the next pending delivery for work. Record a subscriber effect and receipt in one local transaction. Persist an exclusive acknowledged boundary so old receipt cleanup is safe. Retry missing replies. Distinguish a final per-record refusal at intake from failure processing a queued fact.

**Rationale.** A unique key on a PostgreSQL partitioned parent must include the partition key under the [PostgreSQL 16 partitioning rules](https://www.postgresql.org/docs/16/ddl-partitioning.html#DDL-PARTITIONING-DECLARATIVE-LIMITATIONS). A rolling table cannot provide permanent global deduplication. [PostgreSQL locking clauses](https://www.postgresql.org/docs/16/sql-select.html#SQL-FOR-UPDATE-SHARE) support competing queue consumers. Apply `SKIP LOCKED` to heads only. Skipping an arbitrary locked delivery could let the second position overtake the first.

**Alternatives.** A single global queue would couple organizations. Clearing receipts by age can repeat a completed effect after a long outage. Sharing one transaction between a subscriber and the core would cross ownership boundaries. See [delivery](contracts/delivery.md).

## 5. What happens during installation changes?

**Decision.** Coordinate enablement, acceptance and delivery through a dedicated organization lifecycle lock. Read the current uninterrupted enablement period through the core. Coordinate compatible version handover with the head checks and receipt transfer. Separate deployment readiness and service credentials from optional plugin storage.

**Rationale.** [Admission](../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/admit_requirements.py) already coordinates the deployment and organization. The ordinary organization change clock is also needed by a receiving plugin. Holding its write lock across a call could block the receiver itself. Use a separate [advisory lock](https://www.postgresql.org/docs/16/explicit-locking.html#ADVISORY-LOCKS) with a shared lock order. [Version history](../../packages/maxitor/maxitor-core/maxitor/core/migrations/plugins/0001_plugins.sql) distinguishes re-enablement from adjacent enabled versions. [Deployment](../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/deploy_and_install_action.py) currently couples the running version to a schema even though the passport allows storage to be absent.

**Alternatives.** Sampling only current status would admit delayed records from a disabled period. Blocking every switch while a queue is nonempty would prevent a fix to a permanently failing receiver. A fabricated database for the storage-free test would bypass the relevant path. See [state and handover](data-model.md).

## 6. What should a person actually see?

**Decision.** Keep Notes as an ordinary core subscriber. Exercise a direct dependency through a test observer. Give the separately installed Event Log one administrator-approved route for safe summaries of all typed organization facts. Include future enabled plugins and events outside ordinary offers. Record the reviewed Notes titles at delivery. Use the existing [history interface](../../docs/plugins/history.md) for a point per entry, interval totals and a detail card. Show writer time, order by queue position and read history by the subscriber's save time.

**Rationale.** [Creation](../../packages/maxitor-plugin-template/src/maxitor_notes/actions/add_item_action.py) and [rename](../../packages/maxitor-plugin-template/src/maxitor_notes/actions/rename_item_action.py) already emit the required business events. Rename suppresses a no-op. [Invitation acceptance](../../packages/maxitor/maxitor-core/maxitor/core/actions/invitation_choice.py) supplies an organization outside the usual address. [Maxitor's time scale](../../docs/how-to/use-the-time-scale.md) keeps a past view stable.

**Alternatives.** A wildcard on a single writer misses future sources. A general wildcard across writers would expose their payloads to ordinary subscribers. The [journal contract](contracts/organization-journal.md) keeps the role and projection separate. A query against Notes today cannot recover an earlier title. Giving the page access to delivery queues would violate plugin isolation. A complete audit product, a publication event and new Notes buttons are outside the chosen example. See [screens and operations](contracts/operations.md).
