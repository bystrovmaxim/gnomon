# Write a Maxitor plugin: a tutorial

You write a working Maxitor plugin step by step, on the plugin template `packages/maxitor-plugin-template` — the plugin "Notes" (`notes`). The marked quotations come from the example packages, tests and core API. An automated check compares them with their source files. Optional adaptations are labelled as examples. Every chapter ends with something you run and see answer.

The [plugin concept](../concept.md) explains how plugins are built and why; [versioned storage](../versioned-storage.md) explains how a plugin keeps its data and its past. [Compatibility](../compatibility.md) names the core version required by each API. This tutorial is the path through them.

Use the [Core API reference](../core-api.md) to look up a call, its result and its limits. Read [Core and plugin responsibilities](../responsibilities.md) when deciding where a feature belongs. For a link that prevents deletion, follow [Protected references](../protected-references.md).

Before drawing a screen, open the [Maxitor design system](../../design-system/README.md). [Choose a filter in chapter 8](08-the-page.md#choose-a-filter-before-drawing) and [check it in chapter 13](13-tests.md#verify-the-catalog-choice). The [review procedure](../../design-system/review.md) covers an existing control, a missing behavior and separate approval for each screen.

| # | Chapter | What it gives | Written by |
|---|---|---|---|
| 1 | [What you will build](01-what-you-will-build.md) | The plugin, the tools, the local stand running | bystrovmaxim/gnomon#99, bystrovmaxim/gnomon#110 |
| 2 | [A copy of the template](02-a-copy-of-the-template.md) | Your plugin's name and passport, checked, its frontend built as Maxitor builds it | bystrovmaxim/gnomon#99, bystrovmaxim/gnomon#110 |
| 3 | [Your tables](03-your-tables.md) | `schema.yaml`, the keys to the core | bystrovmaxim/gnomon#99 |
| 4 | [Reading](04-reading.md) | A reading action at any moment | bystrovmaxim/gnomon#99 |
| 5 | [Writing](05-writing.md) | A changing action in one transaction, its conflict | bystrovmaxim/gnomon#99 |
| 6 | [The backend](06-the-backend.md) | `app.py`, the gateway's token, the core's roles | bystrovmaxim/gnomon#99 |
| 7 | [A place in the tree](07-a-place-in-the-tree.md) | `navigation.yaml`, list nodes, what Maxitor checks, the page in the right panel, its three kinds of filter | bystrovmaxim/gnomon#103, bystrovmaxim/gnomon#74, bystrovmaxim/gnomon#109, bystrovmaxim/gnomon#115 |
| 8 | [The page](08-the-page.md) | Choose shared controls, place them around a moving canvas and handle drafts, reverts and publishing conflicts | bystrovmaxim/gnomon#102, bystrovmaxim/gnomon#121, bystrovmaxim/gnomon#132, bystrovmaxim/gnomon#123 |
| 9 | [Now and the past](09-now-and-the-past.md) | `at` in the address, `panel.watermark`, the draft private until publication, read only in the past | bystrovmaxim/gnomon#102 (now), bystrovmaxim/gnomon#121 (the draft), bystrovmaxim/gnomon#98 (the past) |
| 10 | [History on the scale](10-history-on-the-scale.md) | The page's history: its kinds of points, bars from its reading action, a card of blocks, Roll back as a publication | bystrovmaxim/gnomon#98 |
| 11 | [Comparing](11-comparing.md) | Diff and Side by side from the page's context, the halo and the faded rest, the stepper and its card, Track through anchors | bystrovmaxim/gnomon#98 |
| 12 | [Presence and following](12-presence-and-following.md) | Follow from Notes to Users, protect writes in one tab and authorize shared records | bystrovmaxim/gnomon#76 |
| 13 | [Tests](13-tests.md) | Verify event receipts, catalog examples, shell controls during pan and zoom, history, Follow, tab permissions and removal | bystrovmaxim/gnomon#99, grown by every step; bystrovmaxim/gnomon#110: the frontend's build; bystrovmaxim/gnomon#115: filters and dates; bystrovmaxim/gnomon#116: the page's history; bystrovmaxim/gnomon#102: the pages now; bystrovmaxim/gnomon#121: the draft, its conflicts and the past; bystrovmaxim/gnomon#98: the history's format 2, comparing and the rollback · bystrovmaxim/gnomon#76 covers following and tab permissions · bystrovmaxim/gnomon#132 covers shell ownership and canvas gestures · bystrovmaxim/gnomon#94 covers removal · bystrovmaxim/gnomon#123 covers the catalog |
| 14 | A release | The wheel, the marketplace | bystrovmaxim/gnomon#92 |
| 15 | [In an organization](15-in-an-organization.md) | Reproduce a blocked removal, resolve the dependency and verify a clean reinstall | bystrovmaxim/gnomon#94 |
| 16 | Versions and compatibility | `requires.maxitor`, `sdk`, the major version | bystrovmaxim/gnomon#77 |
| 17 | [Depending on another plugin](17-depending-on-another-plugin.md) | Keep a provider required or make it optional, call its API, attach an item page and handle revocation. Check optional event rules, follow a delivery gap and protect a published object used by another plugin. | bystrovmaxim/gnomon#95, bystrovmaxim/gnomon#142, bystrovmaxim/gnomon#143, bystrovmaxim/gnomon#140 |

A chapter without a link is written by the step named beside it, once what it describes runs.
