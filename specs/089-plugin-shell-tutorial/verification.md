# Verification — issue 132

The change documents the existing Maxitor 4.12.1 / panel 0.8.0 behavior. No runtime source, schema, package version or graph export changes.

## Chapter audit

| Chapter | Finding and disposition |
|---|---|
| 1 — What you will build | Updated the illustrative build versions and linked the optional API to its minimum core version. |
| 2 — A copy of the template | Explained when older plugins must raise the core lower bound and why Notes keeps its stricter range. |
| 3 — Your tables | Corrected the old schema suffix and included the draft's `note_change` table. |
| 4 — Reading | Reviewed moment and organization isolation; no shell/canvas omission applies. Source quotations pass. |
| 5 — Writing | Reviewed draft writes and publication conflicts; no shell/canvas omission applies. Source quotations pass. |
| 6 — The backend | Updated the illustrative container suffix and made it depend on the installed version. |
| 7 — A place in the tree | Distinguished controls declared through `PanelPage` from navigation declarations and canvas camera state; corrected the path to Published. |
| 8 — The page | Replaced the claim that nothing is pinned with an ownership table, a complete optional Cards/Table API example, URL behavior, phone behavior, contextual buttons, dialogs and gesture checks. |
| 9 — Now and the past | View and filter changes can read at the same fixed moment; they do not return to Now. |
| 10 — History on the scale | Distinguished page pills from the core time pill and removed the obsolete permanent text below the scale. |
| 11 — Comparing | Explained the same content rendering with change marking, per-panel pills and the phone's separate A/B switch. |
| 12 — Presence and following | Kept the Follow walkthrough, write checks and shared API references from #76. |
| 13 — Tests | Added real pan/zoom, touch, history, URL, keyboard, count, font-size and dialog-placement checks, with links to existing regressions. |
| Index and compatibility | Listed the new material and the panel 0.8.0 / core 4.12.1 contract. |

Chapters 14–17 are assigned to the issues listed in the index.

## Verification on the combined tutorial

The original example was checked against panel 0.8.0. After integrating the Follow chapter from #76, the tutorial uses Notes 0.18.0 and Maxitor 4.21.1 in build examples. The Notes passport requires Maxitor 4.17 or later within major version 4. Adding pills leaves this requirement in place.

- `python -m pytest -q tests/scripts/test_plugin_core_api.py tests/scripts/test_tutorial_quotes.py` passed all 46 tests. Changing just the documented `Layers.param` from `string` to `number` broke the chapter 8 source quotation test. The other 45 tests passed. Restoring the quotation brought the suite back to green.
- Extracted the `core-pill-page` TSX example into the core web workspace. TypeScript checked it against panel 0.17.1 with `--noEmit --strict --skipLibCheck --jsx react-jsx --target ES2022 --module esnext --moduleResolution bundler --esModuleInterop`. Changing only `param: "view"` to `param: 7` produced a single TS2322 error. The restored example passed.
- All 73 relative links in the tutorial and compatibility page resolved, including 12 heading anchors.
- Reviewed the navigation and the separate tests for shell placement and Follow. The template keeps its Cards/Table selector in the bottom bar. The chapter 8 example shows how to move that choice to the shell's top-centre pills.

The quotation and reference tests belong to the repository suite. Example extraction and link validation were local checks. The browser receipt and CI results belong to the published commit on the pull request.
