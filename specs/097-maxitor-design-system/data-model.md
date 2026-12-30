# Data model · Maxitor design system

[Plan](plan.md) · [Catalog contract](contracts/catalog.md) · [Review contract](contracts/review.md)

The catalog is built from checked-in definitions and production components. Preview state lasts for one visit. There are no database entities, migrations, runtime approvals or new AOA services.

## Catalog entry

Each production element or visual rule has one stable `id`, one primary `group`, a production `name`, `owner`, source paths and symbols, `purpose`, permitted uses, placement, interaction rules and a guide anchor. `variants` name supported differences. `examples` name one or more interactive demonstrations. `consumers` link to the screens and diagram families that exercise it.

- Use the six [specified groups](spec.md#functional-requirements). One entry can occur in many contexts. A filter shown on three pages has one definition and three references.
- A control shared by the graph viewer and the panel keeps one entry ID. Record each host's supported variants, production sources and examples under that entry.
- Distinguish shared exports, host-owned controls, tokens and placement rules. Resolve public exports against their declaring package. A placement rule points to its host and to a composition that demonstrates it. A token example reads the production value.
- The inventory begins as source evidence in phase 1. Its tracked, machine-readable part becomes the catalog index in core web. The issue lists that inventory and verified differences. The guide and UI link to the same IDs. Do not maintain a second registry in the issue.
- `replaces` identifies the earlier ID when a definition supersedes another. Resolve every live reference, remove the old renderer and retain the replacement history. Reject duplicate IDs, dangling references, cycles and two primary owners for the same element.

## Example and scenario

A stable `exampleId` maps to a production renderer through a typed binding. The example references entry IDs, available variants, optional diagram family, fixture and scenarios. Each `stateId` has supported viewports, starting condition, interaction and expected observable result. A repeated state can cover several controls. Both desktop and phone examples are required for every entry. State coverage consists of explicit pairs because a phone drawer has no desktop counterpart.

Only identifiers and public sample values enter the catalog build. The in-memory example owns its current selection, moment, open overlays, focus, camera and preferences. Reset restores its original fixture. Unmount releases subscriptions, workers and timers. Separate regions own separate state except for documented comparison interactions.

## Design scope and maintainer decision

A feature with UI changes declares reviewable subjects in `specs/<feature>/design.json`. One subject contains a stable `id`, `kind` (component or screen), preview inputs, entry and variant references, scenario source, affected production paths and links to any proposals. Required pairs come from the preview's actual scenarios. A subject can cover several states and both sizes. For admission and regression checks, list the required test paths and commands with the subject. Keep authoring data out of the public bundle.

Record each explicit chat decision under `## Design approval` in that feature's `spec.md`. Explain the decision in prose and store a fenced JSON array with one record per reviewed pair. Each record holds `subject` (the subject ID), `stage`, `stateId`, `viewport` (`desktop` or `phone`), `revision`, `decision` and `date`. A state ID is unique within its subject. One chat decision can cover several pairs, each with its own revision. No conversation transcript or account data is needed.

| Stage | Reviewed object | Required before |
| --- | --- | --- |
| `component` | Isolated candidate and alternatives | Adding the proposed behavior to a shared producer |
| `screen` | Interactive consuming mockup and the versions of entries it uses | Implementing that screen |
| `running` | The implemented catalog on both sizes for #123 | Completing the catalog phase and closing the issue with the current design |

The [revision rules](contracts/review.md#reviewed-revision) distinguish the design from evidence that the implementation matches it. Pending, declined, uncovered or superseded decisions cannot authorize use. Retain prior decisions as history when a subject changes. The specification remains the decision source.

## Proposal and admission

A proposal records the need, attempted entries, alternatives, proposed owner, placement, behaviors, candidate subject and consumers. Link it to the resulting entry or variant. A local arrangement of existing parts only needs the consuming screen's review.

Use `entries` for pre-existing inputs to the isolated preview. A component subject lists the outputs in `provides`, an array of objects with an `entry` ID and optional `variants` for an extension. Its `usage` lists the guide files. Its `bindings`, `fixtures` and `tests` identify the example and the evidence to verify. Each test has a `command` and `paths`. A consuming screen's `proposals` lists the corresponding component subject IDs. This separation preserves an isolated decision when the approved producer is implemented.

| From | Condition | Result |
| --- | --- | --- |
| Need identified | An entry or composition fits | Reuse and reference its ID |
| Unmet need | Isolated proposal ready on both sizes | Pending maintainer review |
| Pending | Declined or revision changed | Revise in isolation or return to reuse |
| Pending | Explicit approval for the current candidate | Implement the shared element and its examples |
| Component approved | Working catalog example, usage documentation and passing tests for the current implementation | Available to a consuming mockup on this branch |
| Available | Consuming screen reviewed and approved separately | Implement the screen, verify it against the approved design |
| Any reviewed scope | A pair is added or a visual input changes | Review the new pair and every pair that depends on a changed input |

Derive readiness from the current inputs and check results. An author-set `ready` flag has no effect. Only inventoried production behavior predating this feature qualifies for the initial baseline. A new variant on an existing entry follows the proposal path.

## Comparison and verification evidence

Keep current results in a fenced JSON array under `## Test evidence` in `verification.md`. Each record holds `subject`, `testedRevision`, `command` and `result`. Each required command needs a `passed` result for the [current tested inputs](contracts/review.md#tested-revision). Changes to the implementation, example binding, fixtures or tests can invalidate a result while the approved preview stays current.

In the same file, document the order of component approval, admission, first use and screen approval for each addition. Link each finding to its entry, source, scenario, size, baseline revision, expected and actual behavior, evidence, chosen owner, fix and regression result. Distinguish an unverified report, a confirmed difference, a documented match and a verified correction. Link approved design changes to their decision. Record unavailable checks as outstanding. An issue checkbox, screenshot or successful check by itself cannot approve a design.
