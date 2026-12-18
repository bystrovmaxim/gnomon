# Contract · Passport, compatibility and navigation

**Proposed for #142** · [State table](../data-model.md#derived-state-for-one-organization) · [Runtime access](access.md)

## Author declaration

Add `plugin-passport-6.schema.json` to the SDK and advertise 6 in [the core's reader list](../../../packages/maxitor/maxitor-core/maxitor/core/maxitor-core.yaml). Keep the core passport at 2. Continue accepting plugin formats 3, 4 and 5 with their existing SDK majors and field rules. Require SDK 2 for format 6. Set the example's lower bounds to the first releases that support this contract. The planned ranges are `maxitor-plugin-sdk>=2.2,<3` and `requires.maxitor: ">=4.25,<5"`. Check these against the actual release versions before publishing. Navigation stays at 3 or 4.

In a format 6 passport the plugin branch of `dependencies` supports both forms below. This fragment illustrates two distinct providers.

```yaml
dependencies:
  - id: org.example.identity
    version: ">=1,<2"
    source: {pip: example-identity}
  - id: org.example.inventory
    name: catalog
    version: ">=2.1,<3"
    optional: true
```

- Omitted or boolean false retains the required fields `id`, `version` and `source` and all existing prerequisite rules. Unmodified required consumers may keep their original passport format.
- To make an edge optional, set `optional: true`, supply the provider's actual `name` and keep the full ID and a valid version range. `source` may be omitted on that branch. If retained it must validate against the existing source schema. It never triggers a download. A plugin distribution must keep other plugins out of Python requirements.
- Use closed, disjoint schema branches. Apply the existing ID and short-name rules, reserved names, case and range validation. Reject non-boolean flags, empty or impossible ranges, self-edges, duplicate IDs or names and contradictory declarations. Check collisions with the consumer and with resolved required names. A different installed package occupying the expected name never satisfies the edge. Never derive names from ID suffixes.
- No optional flag on a core extension. Retain event declarations and evidence checks from format 5. A subscription naming an optional provider fails validation even if it is present. Only the core and required direct plugin sources remain eligible under existing rules.

### Python package checks

The optional declaration and the Python package requirements are separate inputs. No optional entry contributes a package, URL, extra or index lookup to the build. A missing `source` is valid. A public plugin ID, short name and Python distribution name may all differ.

1. For format 6, check applicable `project.dependencies` and wheel `Requires-Dist` even without an `events` block. Reuse SDK validation and canonical Python names. Reject a known plugin distribution using `source.pip` or the matching passport and distribution from an explicitly supplied local wheel. Never fetch a provider for this check.
2. When metadata cannot identify a distribution, leave offline validation independent of its presence. At the existing [backend image check](../../../packages/maxitor/maxitor-core/maxitor/core/plugins/plugin_processes.py), inspect installed distribution metadata before first use or reuse of a format 6 image. Refuse a second distribution declaring `maxitor.plugins` entry points or carrying its own plugin passport. Exclude the reviewed consumer itself. Read metadata without importing plugin code. Ordinary libraries and the SDK remain valid.
3. Test the same project with and without the optional declaration. Python requirements and package acquisition must be identical. A separate invalid Python requirement can cause pip to fetch a package before its identity is known. The image check prevents that environment from serving requests.

## Attachment

A consumer may omit all foreign nodes. To add a page, reference the declared short name and a public provider node. Example of one top-level entry under `nodes` in navigation 4, assuming the provider's item supplies `item_id`.

```yaml
- id: inventory-summary
  attach: catalog:item
  title: Summary
  icon: note
  order: 120
  page: /summary/{item_id}
  roles: [member]
```

1. Validate the entire local file before pruning, including descendants. Reject duplicate or cyclic local nodes, invalid references, malformed paths, local key errors and missing core parents. Resolve foreign parents only against direct declarations. Legacy required references that need a selected release for their name still receive their strict installation check. An unresolved foreign prefix cannot silently become optional.
2. Build in provider-first order after rejecting active cycles. Resolve optional names against the exact eligible ID. If the provider, parent node or required inherited key is missing, mark the affected attachment unavailable with its reason. A change in another branch cannot mask a malformed declaration.
3. Prune the whole unavailable branch by ancestry, including descendants declared separately. Preserve independent roots, valid siblings, existing tie order, role filters, `opens` behavior and ordered scope keys. Keep the complete source so restoration adds the branch exactly once. A missing attachment never removes the API edge.
4. Check the role-filtered set and the current authorized item on open. A page template alone does not grant access. A provider list failure grants nothing and is retryable when transient.

## Compatibility and author checks

| Surface | Required behavior |
| --- | --- |
| [Shared validation](../../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/checks.py) and [wheel admission](../../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/check_version_action.py) | Apply identical schema, cross-edge, navigation and evidence checks to source and built wheels. Save optional rows only at successful review. |
| [SDK compatibility](../../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/compat.py) | Carry optionality and expected name through parsing. Check requirements for the installed set. Evaluate cycles over the eligible active set. Keep existing refusal types and stable closed cycle paths. Use the existing range matcher. |
| [Author CLI](../../../packages/maxitor/maxitor-web/maxitor/web/plugin_check.py) | Exclude optional edges from required catalog selection and acquisition. A project without its provider passes if otherwise valid. An explicit proposed set may demonstrate a connection or cycle. Offline validation gives no runtime authority. |
| [Event catalog](../../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/events/catalog.py) and [subscription checks](../../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/events/subscription.py) | Cover format 6 at each passport, SDK and evidence gate, including mandatory SDK 2 wheel evidence for a package without subscriptions. Filter optional sources before matching names or wildcards. Saved inventories and recipient selection continue using required edges only. |

The integration contract is the provider's public release range plus existing compatibility checks. A catalog offer, process health, a matching display title or a file containing an action name proves neither a selected version nor an API promise.
