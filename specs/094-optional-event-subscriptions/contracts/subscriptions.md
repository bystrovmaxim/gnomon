# Contract · Declaring and checking optional subscriptions

[Specification FR-001–FR-006](../spec.md#reviewed-access) · [Release evidence](../data-model.md#existing-release-evidence) · [Existing declaration rules](../../091-plugin-events/contracts/declarations.md)

## Author input

Use [plugin passport 6](../../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/schemas/plugin-passport-6.schema.json). The dependency declares optionality once. `from` uses the full package identity. There is no new runtime subscription method. The following is the relevant fragment of the standalone test observer. The lower bounds are planned release targets.

```yaml
passport: 6
sdk: 2
requires:
  maxitor: ">=4.26,<5"
  node: ">=22"
dependencies:
  - extension: events
    version: ">=1.5,<2"
  - id: io.github.bystrovmaxim.notes
    name: notes
    version: ">=0.21,<1"
    optional: true
events:
  receives:
    - from: io.github.bystrovmaxim.notes
      events: [ItemAddedEvent]
      channels: [business]
      levels: [info]
      receiver: /events/item-added
    - from: io.github.bystrovmaxim.notes
      events: [ItemRenamedEvent]
      channels: [business]
      levels: [info]
      receiver: /events/item-renamed
```

A single subscription with one receiver that accepts both named inputs has different semantics. Replace the entire `receives` list with the following list. The receiver action must actually declare both closed input types.

```yaml
- from: io.github.bystrovmaxim.notes
  events: [ItemAddedEvent, ItemRenamedEvent]
  channels: [business]
  levels: [info]
  receiver: /events/items
```

| Selected provider | Two separate rules | One list |
| --- | --- | --- |
| Absent from the catalog | Two pending checks, no access | One pending check, no access |
| Visible but uninstalled or disabled | Two inactive | One inactive |
| Direct, approved, only addition compatible | Addition active, rename inactive | Entire rule inactive, identify rename |
| Both compatible at 10:20 | Preserve any uninterrupted grant. Start the newly compatible one at 10:20. | Both begin at 10:20 if previously incomplete. |
| Outside the dependency range | Neither receives anything | Neither event qualifies |

These are example identities only. A consumer can have multiple providers. A provider needs no knowledge of its consumers. Never resolve a source by a short name alone, import its package, fetch it or add a Python dependency to satisfy this declaration.

For the mixed variant keep the same subscriber identity in a separate test release. Add a core rule and a direct required writer with its own public event. The mandatory source must be present for the mixed release. Run the empty-catalog example only with the standalone variant. Keep the format 5 control unchanged. See [packaged proof](../quickstart.md#packaged-proof).

## Validation stages

1. **Structural admission.** Keep version, wheel, hash, SDK and extension checks. Require a valid direct dependency for every non-core writer, reject self-reference, ambiguous identities, duplicated optional and required declarations, malformed or omitted dimensions, undeclared receiver paths and indirect sources. Check receiver action uniqueness, generated route `/p/{name}/api/{organization}{path}`, exclusive `EventsRole` and closed SDK envelopes. These checks run with an empty catalog. A dependency without a subscription has no event capability.
2. **Local receiver checks.** A named rule requires a `ReceivedEvent[E]` branch. An event-name wildcard requires `ReceivedAnyEvent`. Validate the entire union's local structure and permitted kinds immediately. Defer only source-dependent payload comparisons for declared optional inputs. Reject unrelated alternatives and malformed branches. Missing evidence must never turn a malformed envelope into a valid receiver. Preserve strict branch coverage for core and required sources.
3. **Conflicts.** Compare the complete declarations before removing inactive rules. Two rules overlap when the writer matches and each dimension intersects, including future matches of `any`. Different receivers for overlapping inputs reject the release in either order, even without a provider. Equivalent matches to the same action yield one delivery. Journal access remains a separate, mutually exclusive declaration.
4. **Per-release comparison.** Preserve [the SDK's existing required checks](../../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/events/subscription.py) across every supported known required writer. For an optional source, report each available release independently. Verify identity, short name, range, graph evidence and public offer. Never combine offers or field compatibility across releases. A missing catalog entry yields a pending check. An incompatible optional contract explains the inactive rule without rejecting either valid plugin.
5. **One rule at a time.** Require each explicit event and each requested channel/level combination in that same event's real offer. Reject a private type even when both other dimensions are wildcards. Check each named input against the public field schema using SDK projection rules. A missing event, combination or compatible branch deactivates the entire rule. Emit no partial matches. A wildcard imposes no list of future values. Match only concrete public tuples and preserve review of security, debug and future scope.
6. **Activation.** For the organization, use only the selected compatible releases, both enablements, direct #142 decision, current authorization and effective rules. Catalog presence and static success confer no authority. Re-evaluate both directions on relevant changes. Preserve API and page availability when only a subscription is incompatible.

## Shared result

Preserve the existing CLI invocation `maxitor plugin check <project> --core <version> --extension events=<version> [--event-catalog <path>]` and its repeatable catalog option. Keep `check()`'s error-list contract. Print optional diagnostics separately. A valid subscriber without the provider exits 0. Structural failures, a missing required source or an invalid required contract exit nonzero.

Use one SDK contract comparison for the author, wheel review, installation and activation. Keep declaration ordinal, canonical writer ID, exact release and digest when known, receiver, compatible combinations and a stable reason with offending field. The offline result describes compatibility only. The [marketplace](marketplace.md) adds actual status and organization access. Report the same defect at the same declaration for identical evidence.

- In `plugin_requirements.py` replace the format 6 optional-source prohibition only for explicit direct dependencies. Keep formats 3–5, earlier SDK consumers, core passport 2 and event contract 1 unchanged.
- In `events/subscription.py` and `events/envelope.py` separate local checks from individual release comparisons. Keep required writer inventory, version drift, digest, SDK and public contract evolution checks. Preserve mixed required and optional receiver unions without a blanket exemption.
- Load both dependency sets as model links in the registry resource. Supply full or partial release entities to `CheckEventInventoryAction` and keep `plugins/event_inventory.py` limited to technical representation or SQL definitions. Carry the verified provider short name and preserve ordinal through projection. Read payload schemas as well as visible offers. Apply the comparison to CLI catalog checks, `CheckVersionAction`, deployment admission, setup compatibility and preview. Save the complete declarations even when inactive.
- New feature consumers declare a supporting core and events extension. Refuse incompatible combinations at setup and activation. Existing releases that declare an optional dependency alone gain nothing. The SDK's existing connection discovery and plugin delivery body remain unchanged.
- A change from required to optional or the reverse is a [planned change](delivery.md#planned-changes). Check both directions on distinct immutable releases of the same subscriber. Validate the new kind normally, including mandatory provider presence on the required side.

## Acceptance examples

Test the two fragments against identical release evidence and reversed rule order. With only addition supported the expected active counts are **1** and **0**. With both supported the counts are **2** and **1**. One event still yields one position in both cases. Repeat with an incompatible field, a channel/level split across offers, duplicate same-action coverage and an inactive conflicting path. Replace both package identities and repeat. A change in outcome solely because the sample names changed is a defect.
