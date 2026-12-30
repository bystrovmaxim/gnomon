# Contract · Concept graph and its readers

[Model and field meanings](../data-model.md) · [Verification guide](../quickstart.md)

The public artifact of #64 is the [saved concept graph](../../059-maxitor-concept/model/graph.json) and its interpretation in spec 059. The consumers are the existing Maxitor viewer, readers comparing model versions and future plugin authors. This issue adds no application endpoint, event, database contract or plugin dependency.

## Producer and compatibility

- Run [build_graph.py](../../059-maxitor-concept/model/build_graph.py) in a fresh process with the repository's pinned AOA revision. The script imports `enterprise_model` as its assembly point and emits one UTF-8 JSON graph to stdout. Keep unrelated Maxitor service and plugin classes out of this process.
- Register one `maxitor-concept` entry in [graph-builder.toml](../../../graph-builder.toml) with the repository root as the working directory. Its command is `uv run --extra dev python specs/059-maxitor-concept/model/build_graph.py` and its file is `specs/059-maxitor-concept/model/graph.json`.
- Use the published [protocol schema](../../../packages/open-gnomon-protocol/graph/2.0.json) matching the actual exporter. At the pinned revision this is 2.0. Validate before writing. Let the standard writer normalize whitespace and key order. Fresh builds must produce the same normalized bytes.
- Preserve the graph path, model version path, domain names, entity class names and meanings of retained links. Moving declarations can change module-qualified node and edge IDs. Enumerate old and new IDs by unique entity label and field for review. Regenerate current deep links from exported domain IDs. Historical snapshots keep their original identifiers. Do not patch generated IDs or add duplicate compatibility entities.

## Observable graph

Use full node IDs for edge resolution within a revision. Locate a class by its unique label and node type when comparing revisions. A missing, duplicate or dangling match fails the check. The four resources and domains have separate jobs.

| Producer output | Reader assertion |
| --- | --- |
| `Entity → domain → Domain` | One outgoing domain edge for every concept entity, including both dictionaries and both software system variants. |
| `Resource → resource_entity → Entity` | One incoming storage edge per concept entity. Each resource's entity set exactly matches the [ownership table](../data-model.md#ownership). No domain assigned to a storage stub. |
| `entity_relation` | Match `source_id`, `target_id` and the properties `field_name`, `relation_type`, `cardinality`, `optional`, `has_inverse` and `inverse_field` when present. Distinct fields between the same endpoints survive independently. |
| Specializations | The software system head covers both dictionary values exactly once. Each variant links back to the same head. |
| States and lifecycles | Retain user, initiative, story and plan step transitions. Lifecycle states add no extra business records to storage counts. |

### Required relationship examples

`one` below denotes a required single link unless marked optional. A non-null `many` field admits an empty collection. At the pinned revision each edge ID joins the source ID, `entity_relation` and the field name with a vertical bar. Check both edges for reciprocal links. Every cross-package link has `has_inverse=false` and no inverse field. The model describes a logical relationship across owners and makes no promise of shared storage.

| Origin and field | Target | Declared direction | Inverse |
| --- | --- | --- | --- |
| Business area · `boundary` | Boundary | one | none |
| Business area · `owner` | User | optional one | none |
| Software system · `responsible_function` | Business area | one | none |
| Software system · `served_functions` | Business area | many | none |
| Software system · `containers` | Container | many, composition | `software_system`, one |
| Container · `boundary` | Boundary | one | none |
| Container · `published_interfaces` | Interface | many, composition | `publisher`, one |
| Container · `used_interfaces` | Interface | many | `consumers`, many |
| Story map · `boundary` | Boundary | one | none |
| Stage · `business_area` | Business area | one | none |
| Stage · `owner` | User | optional one | none |
| Stage · `user_stories` | Story | many | `stage`, one |
| Plan step · `container` | Container | one | none |

Reject a direct container-to-function edge, a second owner field on a system variant, or any inverse from a provider to a consuming package. Keep the optional person responsible for a product distinct from the system that owns a container. There is no stored system-to-system link. Trace each dependency through the consuming container, used interface, publishing container and their two systems.

The three optional destination fields are `repository_url`, `graph_url` and `service_url`. The two optional repository details are `repository_branch` and `repository_graph_path`. Confirm descriptions distinguish these five fields and the two independent graph sources. Check [repository changes](../data-model.md#repository-changes) through examples. The old history and live field names remain only in the [mapping](../data-model.md#container-sources).

## ERD projection

Use the existing [entity listing action](../../../packages/maxitor/maxitor-web/maxitor/web/model/diagrams/actions/list_entities_action.py) against the exported document in memory. Request all four domains with neighbors disabled for the ownership count. Verify four resources, `storage_known` true and one expected resource ID per entity. Inspect request-wide relations for links spanning slices. Repeat the Landscape selection with one-hop neighbors to inspect the two outgoing business roles.

The two system-to-function rows must have distinct `source_field` values, null `target_field` and respective `target_cardinality` values `one` and `zero_many`. A one-way link declares only the named direction. The existing viewer infers the opposite marker. Explain in spec 059 that several systems may serve the same function and that the complete Story Map reference permits one map per boundary. Check those facts independently of the inferred markers.

The model and graph descriptions must distinguish existing organization membership and boundary associations from the proposed access rules in #16. Check one stage in Story Map and no stage in Backbone. In the viewer, match logical groups by domain and physical groups by resource. A chart opening successfully is insufficient if an entity, storage assignment or named role is missing.

## Limits of the graph

The ERD describes types. The pinned export records the integer type of a function's position without its lower bound. Verify that constraint directly on the model. Use the worked examples and negative cases in the [verification guide](../quickstart.md) for boundary equality, exactly one external entry point, assignment retention, deletion blockers, selected functions, independent bindings and source interpretation. Test in isolation from any installed plugin. Authorization enforcement, imports and service availability remain outside this contract.
