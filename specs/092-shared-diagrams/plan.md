# Implementation Plan · Shared diagrams for Maxitor and its plugins

**Branch** `feature/issue-145-shared-diagrams` · **Date** 2026-12-17 · **Baseline** `fa21a9d12b94da10728a43197df5d06fb941beff`

**Input** [Clarified specification](spec.md) · [Requirements review](checklists/requirements.md) · [Issue #145](https://github.com/bystrovmaxim/gnomon/issues/145) · Step 14 of [#72](https://github.com/bystrovmaxim/gnomon/issues/72)

## Summary

Extract the five existing drawings into one versioned TypeScript package, `gnomon-graph-viewer`. The first consumer is the current viewer. Diagrams A and B are small, separately installable Maxitor test plugins that use the same package and example data.

**First step.** Record the current viewer. The first code move after that is the invitation lifecycle. Open its saved link, compare the drawing and controls, and check that all four untouched families still open. Move on only after that comparison passes.

## Implementation sequence

The [tasks](tasks.md) follow the seven phases of [#145](https://github.com/bystrovmaxim/gnomon/issues/145). Each phase has an observable result.

| Phase | Work in order | Ready to continue when |
| --- | --- | --- |
| 1 · Reference | Freeze the conditions. Capture two real revisions, the separate rename case, images, identities and timings. | The unchanged viewer can replay the reference. No drawing has moved. |
| 2 · Viewer | Extract lifecycle, use cases, events, ERD with its worker, then the progressive map. Switch the viewer and remove the displaced source after each move. | All five work through the original links, controls and data path without a plugin. |
| 3 · Examples | Show one lifecycle in A. Add the other views, stage the same example in B, then check manual installs, Now, Follow and independent regions. | A and B work alone and together with the viewer server off. |
| 4 · Library versions | Build A and B with R1. Rebuild A with R2, then again with R1. | The examples load R1/R1 → R2/R1 → R1/R1. B is built once. Both graph revisions stay fixed. |
| 5 · Verification | Compare the final viewer with the reference in three engines. Measure five matched production pairs per condition. | Every difference is reviewed. Each timing passes independently. |
| 6 · Guide | Ship the full API guide, a walkthrough for adding a diagram family and runnable examples. Run the documented two-plugin exercise from distributed materials outside the checkout. | Every public item is covered. Examples give the expected results and all internal links resolve. |
| 7 · Release | Check generated graphs, versions, locks and evidence. Finish with the release article. | Tested artifacts and final pins agree. |

## Design boundaries

| Owner | Work in #145 | Keep unchanged |
| --- | --- | --- |
| [Viewer and package](contracts/viewer.md) | Move the existing layout, drawing and interaction code one family at a time. Add typed inputs, readers, tools and notifications as needed by that family. | Server preparation, endpoints, request granularity, graph formats, saved addresses and the viewer's room behavior. |
| [Plugin page](contracts/panel.md) | The plugin owns the standard page. The package supplies content, controls and visible target positions. Start with the package adapter. Only a demonstrated gap can justify a narrow, optional panel binding. | Maxitor owns navigation, Now, camera gestures, presence, Follow, authorization and transport. |
| [Diagrams A and B](contracts/fixtures.md) | Two independent wheels with private reads of the same fixed graph pair. Each carries a pinned library release. Limit local demo publication and hash checks to those two offers. | Manual admin installation, existing marketplace UI, Notes and Event Log. No example offers in production. |
| [Library version check](contracts/delivery.md#independent-library-builds) | Change only A’s drawing library pin in isolated build inputs. Verify the loaded versions, digests and drawings. | B’s build, plugin code, example data and installed plugins. |

Updating installed plugins, [Container Graphs #77](https://github.com/bystrovmaxim/gnomon/issues/77), [Graph Preview #148](https://github.com/bystrovmaxim/gnomon/issues/148), repository access, graph import, website embedding, exports and configurable tool sets are outside this issue.

## Technical context

- The baseline uses Maxitor 4.23.0, `@maxitor/panel` 0.17.1, `@maxitor/tokens` 0.5.2, SDK 2.1.0, Python 3.12+, uv and pinned AOA `5036ae06`. Use the normal gateway, installer, PostgreSQL 16 test environment and offline frontend builder.
- Use Node 22, npm locks, React 19, TypeScript, Vite 6 and the existing Next.js 16 plugin build. Reuse Sigma, Graphology, WebGL, Graphviz WASM, SVG and the ERD worker. Preserve lazy loading and the reviewed npm allowlist.
- Test with pytest, TypeScript, Vitest, Chromium, Firefox and WebKit. The [verification contract](contracts/verification.md) covers ten ERD combinations, three participants, two simultaneous regions, the 30-copy map and one 1,000-table ERD target (1,020 actual tables). Apply the [agreed additional time](contracts/verification.md#operation-budgets) to each operation's original median independently. Keep raw measurements and report every increase. Keep previous targets and [#87](https://github.com/bystrovmaxim/gnomon/issues/87) gaps visible.

## Project structure

| Location | Responsibility |
| --- | --- |
| `packages/gnomon-graph-viewer/` | Package, five families, shared code, Maxitor binding, tests, guide and examples |
| `packages/maxitor/maxitor-web/client/` | Current viewer, reader adapter and existing measurement scripts |
| `packages/maxitor-plugin-diagram-a/` and `packages/maxitor-plugin-diagram-b/` | Independent SDK packages, frontend locks and private example inputs |
| `tests/shared_diagrams/` | Reference capture, shared example source and checks using the existing Maxitor test environment |
| `tests/packaging/`, `tests/scripts/` and `scripts/` | Narrow changes to package, demo, graph and build checks |

Use the [research](research.md) and [data model](data-model.md) for design details. The [walkthrough](quickstart.md) describes how to reproduce the checks.

## Constitution check

Follow the [constitution](../../.specify/memory/constitution.md) and [repository rules](../../AGENTS.md). No exception, database change or AOA update is planned.

- Keep fixture reads behind an injected resource. Use thin gateway adapters and typed actions with explicit connections and role checks. Keep installer authority outside plugin tokens. Reuse production assets and change signs.
- Resolve critical findings before implementation. Use focused adversarial checks in each phase. After focused tests pass, refresh affected service graphs with `./update-graphs.sh` and include them in the same phase. Keep one phase per authorized commit.
- Complete the feature checks before finishing the guide. Keep package changelogs current and write the repository article last. The PR runs the closing CI suite. Local browser checks accompany an authorized push.

## Traceability

| User story | Requirements | Gates | Phases |
| --- | --- | --- | --- |
| 1 · Current viewer | FR-001, FR-002, FR-003, FR-004, FR-013 | SC-001, SC-006 | 1, 2, 5 |
| 2 · Plugin reuse | FR-001, FR-003, FR-004, FR-005, FR-008, FR-010, FR-011 | SC-003, SC-005 | 2, 3, 5 |
| 3 · Follow | FR-004, FR-005, FR-006, FR-007, FR-008 | SC-002 | 3, 5 |
| 4 · Independent views | FR-005, FR-008, FR-009, FR-010 | SC-004 | 2, 3, 5 |
| 5 · Independent library versions | FR-011, FR-012, FR-013 | SC-005 | 3, 4, 5, 7 |
| All · Documentation | FR-014 | SC-007 | 6, 7 |
