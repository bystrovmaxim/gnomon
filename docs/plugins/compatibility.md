# Which version brings what

A plugin says the cores it runs with in `requires.maxitor` of its passport and is built with the core's `@maxitor/panel`; [the plugin concept](concept.md), section 3.3, explains the check. This page names the versions that bring the shell and history APIs, so an author knows the lower bound to write.

| Part | Brought by | What a plugin writes |
|---|---|---|
| [Plugin passport format 4](#requiring-a-core-extension) | Maxitor 4.22.0, `maxitor-plugin-sdk` 1.11.0 | Use `passport: 4` and a core range starting at 4.22 when a plugin needs a core extension. |
| [Notes 0.18.0](../../packages/maxitor-plugin-template/src/maxitor_notes/maxitor-plugin.yaml) | Maxitor 4.17.0 | Keep the template’s `requires.maxitor: ">=4.17,<5"` when adding page pills. See the [core API](core-api.md) for shared services. |
| Page-view pills with a custom query parameter, accessible label and optional icons | Maxitor 4.12.1, `@maxitor/panel` 0.8.0 | `PanelPage.layers` with `param`, `label`, `default` and `options`; `requires.maxitor: ">=4.12.1,<5"`; the shell keeps the pills outside the canvas transform ([tutorial example](tutorial/08-the-page.md#create-page-pills-through-the-core-api)) |
| The time scale: the pill, its card, a moment kept to the minute or the second, "now" and the hatched future | Maxitor 4.11.0 | nothing: every page has it |
| History format 2: `kinds`, `small`, `flag`, `actions` | Maxitor 4.11.0, `maxitor-plugin-sdk` 1.9.0 (`history-2.schema.json`) | `history` in `PanelPage`; `requires.maxitor: ">=4.11,<5"` |
| Bars from the reading action over a stretch | Maxitor 4.11.0 | the reading action mounted at `history/<action>` |
| A card of blocks | Maxitor 4.11.0, `maxitor-plugin-sdk` 1.9.0 | the card action answers `{ blocks }` |
| Diff and Side by side, the page's context | Maxitor 4.11.0, `@maxitor/panel` 0.7.0 (`useMoment`) | `history.compare` in the passport |
| The halo and the fading | `@maxitor/panel` 0.7.0 (`marks.css`) | `data-change` on each element |
| `ChangeStepper`, `DiffCard`, `StatusIcon`, `VersionsBetween`, `useCounts` | `@maxitor/panel` 0.7.0 | the page draws them in a comparison; `DiffCard`'s `beside` names the element it stands by |
| `StatusDisk`, `changeFilterRows` | Maxitor 4.12.0, `@maxitor/panel` 0.7.1 | production status SVGs and complete Changes rows; `requires.maxitor: ">=4.12,<5"` |
| `PersonDisk` | `@maxitor/panel` 0.7.0 | a person on a card, as a table and a filter draw them |
| Track through anchors | Maxitor 4.11.0, `@maxitor/panel` 0.7.0 | `data-room-anchor` on what the page draws |
| An action on a milestone, `useBackToNow` | Maxitor 4.11.0, `@maxitor/panel` 0.7.0 | `actions` in the history and `onMilestoneAction` |

History format 1 — a milestone's closed `kind`, `minor`, `release`, the legend's words — is not read by Maxitor 4.11.0; `history-1.schema.json` left `maxitor-plugin-sdk` with 1.9.0. A plugin built for an earlier core keeps its pages and its moment, and its scale shows one moment with no points until it gives format 2.

## Requiring a core extension

An organization installs a plugin. A platform administrator selects extensions
for the entire installation. For example, a reporting plugin might need a
particular version of a shared service. The following format 4 fragment uses
`probe`, a test extension. The ordinary plugin dependency retains its source.

```yaml
passport: 4
requires:
  maxitor: ">=4.22,<5"
dependencies:
  - id: io.github.acme.tags
    version: ">=1.0,<2"
    source:
      pip: acme-maxitor-tags
  - extension: probe
    version: ">=1.0,<2"
```

Each extension entry accepts only `extension` and `version`. Declare each
target once. The requirement grants no permissions and cannot trigger setup.
Keep passport 3 when the plugin has only ordinary dependencies and must also
work on a core that reads only 3.

### Check the project offline

For a project whose only dependency is the `probe` entry above, run the
following from the project directory with `maxitor[plugins]` installed.

```bash
maxitor plugin check . --core 4.22.0 --extension probe=1.1.0
```

| Supplied release | Result |
|---|---|
| No `--extension` | `extension_missing` for `probe >=1.0,<2` |
| `probe=1.0.0` or `probe=1.1.0` | Accepted |
| `probe=2.0.0` | `extension_range` with the observed version 2.0.0 |

Repeat the option for distinct extensions. The command uses only those releases.
For a plugin that also needs another plugin, the offline check still reports
an absent plugin dependency. The [SDK](../../packages/maxitor-plugin-sdk/README.md#deciding-compatibility)
can evaluate a complete set of plugin passports together.

Use `--core-wheel <path>` when checking a different version of Maxitor. An
explicit wheel supplies the version, supported formats and SDK major even when
its version matches the installed build. An older wheel needs no socket catalog
for this check. With a sufficiently wide core range, Maxitor 4.7.0 still refuses
navigation format 4 and Maxitor 4.21.1 still refuses plugin passport format 4.
An incompatible target exits with 1. A missing required wheel argument or a
duplicate extension argument exits with 2.

### Check another build

From the repository root use the unmodified format 3 Notes project. The [isolated stand](../how-to/run-the-core-locally.md#run-a-core-extension) prepares historical target wheels under `$RUN_DIR/targets`. For your own deployment use the exact wheel from that release.

```bash
PROJECT=packages/maxitor-plugin-template
OLD="$RUN_DIR/targets/maxitor-4.21.1-py3-none-any.whl"
maxitor plugin check "$PROJECT" --core 4.22.0
maxitor plugin check "$PROJECT" --core 4.21.1 --core-wheel "$OLD"
```

Expect `the plugin fits maxitor 4.22.0` and `the plugin fits maxitor 4.21.1`. Without the second command's wheel, expect `requested maxitor 4.21.1, installed 4.22.0, supply --core-wheel` and exit 2. An unreadable file or a 4.7.0 wheel for that request exits 1. Use the installed core for `maxitor plugin build`. The historical target supplies metadata for review only.

### Read the result in Settings

A structurally valid offer stays visible. Its card and details report the required range and the active release. The organization can act on a plugin. Only a platform administrator can select extensions.

| Stage | What happens when `probe >=1.0,<2` cannot be satisfied |
| --- | --- |
| No active release | The card shows `Requires probe >=1.0,<2, missing`. A selected update alone cannot satisfy the requirement. |
| Active 2.0.0 | The card shows `Requires probe >=1.0,<2, installed 2.0.0`. Install stays disabled for either conflict. |
| Install, retry or enable | The plugin must fit the active set **and** any pending selection. HTTP 409 with `extension_missing` or `extension_range` leaves the prior state intact. The response distinguishes `active` from `selected`. |
| Install already queued | A successful request enters `installing`. If a later selection conflicts, the worker records `failed` with the reason before provisioning or enabling. Retry after the platform administrator restores compatibility. |
| Platform setup or startup | Every organization's `enabled` and `disabled` versions must fit. An installed 1.0.0 plugin requiring this range blocks a move to 2.0.0 even when disabled. Queued, failed and removed versions do not block setup. |

For multiple requirements supply every distinct ID. A compatible first release cannot compensate for a missing second one. Format 3 dependencies always name a plugin and its source. Format 4 permits both shapes together. It rejects duplicate extension IDs and an extension entry with a source. A plugin and an extension of the same name cannot satisfy one another's requirements. See the [installer checks](../../packages/maxitor/tools/plugin-installer/README.md#protecting-installed-plugins).
