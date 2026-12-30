# Which version brings what

A plugin says the cores it runs with in `requires.maxitor` of its passport and is built with the core's `@maxitor/panel`; [the plugin concept](concept.md), section 3.3, explains the check. This page names the versions that bring the shell and history APIs, so an author knows the lower bound to write.

| Part | Brought by | What a plugin writes |
|---|---|---|
| [Design system](../design-system/README.md) | Maxitor 4.29.0, core web 1.27.0, panel 0.21.0 and Notes 0.23.1 | Open `/design-system` to try the production controls. Set `persistCardPreference={false}` on `PanelDocument` only for isolated previews. Require Maxitor 4.29.0 or later when using this prop. |
| [Permanent removal](core-api.md#remove-one-installation) | Maxitor 4.28.0, SDK 2.5.0, installer 1.11.0, panel 0.20.0, Notes 0.23.0 and Event Log 1.4.0 | Guard installation writes and declare the full storage scope. Review every deployed copy before removal. |
| [Protected references](#protected-references) | Maxitor 4.27.0, `maxitor-plugin-sdk` 2.4.0, installer 1.10.0, runner 1.4.8 and Notes 0.22.0 | Use passport 7, SDK 2, `references.version: 1` and the plugin's database schema. |
| [Optional event subscriptions](#optional-event-subscriptions) | Maxitor 4.26.0, `maxitor-plugin-sdk` 2.3.0, `events` 1.5.0 | Use passport 6, SDK 2 and a rule for the exact optional provider. |
| [Optional plugin dependencies](#optional-plugin-dependencies) | Maxitor 4.25.0, `maxitor-plugin-sdk` 2.2.0, `@maxitor/panel` 0.19.0 | Use passport 6 and SDK 2. Use `usePageUnavailable` to report a denied contextual page. |
| [Delivery diagnostics and journal approval](../extensions/events/index.md#review-incoming-access) | Maxitor 4.23.0, `events` 1.3.0 | Use the SDK 2 writer for health reporting. A journal receiver also needs explicit approval for each wheel. |
| [Plugin passport format 5](../../packages/maxitor-plugin-sdk/README.md#checking-event-subscriptions) | Maxitor 4.23.0, `maxitor-plugin-sdk` 2.0.0 | Use `sdk: 2`. Any `events` section requires the `events` extension. |
| [Plugin passport format 4](#requiring-a-core-extension) | Maxitor 4.22.0, `maxitor-plugin-sdk` 1.11.0 | Use `passport: 4` and a core range starting at 4.22 when a plugin needs a core extension. |
| Notes 0.21.0 and [Event Log 1.3.0](../../packages/maxitor-plugin-event-log/src/maxitor_event_log/maxitor-plugin.yaml) | Maxitor 4.23.0, SDK 2.1, `events >=1.4,<2` | Install independently. Each uses format 5. The administrator approves each Event Log wheel and access to all supplied plugin fields. Earlier journal receivers with the old envelope require a coordinated upgrade. |
| Notes 0.18.0 | Maxitor 4.17.0 | Existing installations can use the earlier SDK 1 release without event capture. |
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

## Optional plugin dependencies

Maxitor 4.29.0 publishes [core passport 2](../../packages/maxitor/maxitor-core/maxitor/core/maxitor-core.yaml) through `GET /api/v1/core/passport`. The core accepts the following combinations. The navigation column lists the formats this release reads. Use navigation 4 for new pages.

| Plugin passport | SDK major in the plugin | Navigation | Dependency declarations |
| --- | --- | --- | --- |
| 3 | 1 or 2 | 3 or 4 | Required plugins with a source |
| 4 | 1 or 2 | 3 or 4 | Also required core extensions |
| 5 | 2 | 3 or 4 | Also event declarations with a required events extension |
| [6](../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/schemas/plugin-passport-6.schema.json) | 2 | 3 or 4 | Also optional plugins with an exact ID, short name and version range. A separate rule can select their public events. |
| [7](../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/schemas/plugin-passport-7.schema.json) | 2 | 3 or 4 | Also protected reference target types and direct uses. |

For the [Dashboard example](../../packages/maxitor-plugin-dashboard/README.md), set `passport: 6`, `sdk: 2`, `requires.maxitor: ">=4.25,<5"` and `maxitor-plugin-sdk>=2.2,<3`. This core supplies panel 0.19.0. Notes 0.21.0 used format 5. [Notes 0.22.0](../../packages/maxitor-plugin-template/src/maxitor_notes/maxitor-plugin.yaml) uses format 7 and still requires `events >=1.4,<2`. Dashboard needs neither that extension nor the Notes distribution for its independent page. A core whose `reads.plugin-passport` omits 6 refuses the new format even when a provider is enabled.

A required dependency still needs `id`, `version` and `source`. On formats 6 and 7, omitting `optional` or setting it to the boolean `false` has the same result. On earlier formats omit the field entirely. To migrate, preserve the ID and range, add the provider's actual `name` and set `optional: true`. A source is optional metadata for this branch. Extension requirements always remain mandatory. Use the release floors below if the plugin also subscribes to that provider.

Check the [source and built wheel](tutorial/17-depending-on-another-plugin.md#check-the-packages) against the intended core. The SDK can identify a plugin distribution from `source.pip` or a supplied wheel. It cannot infer a Python package name from a passport ID. Before serving a format 6 or 7 backend, the runner checks installed distribution metadata for extra plugin entry points and passports. A mistaken Python requirement could already have caused a package download. Keep all other plugins out of `project.dependencies`.

## Protected references

Maxitor 4.27.0 advertises [plugin passport 7](../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/schemas/plugin-passport-7.schema.json). A participant sets `sdk: 2`, `requires.maxitor: ">=4.27,<5"` and a package dependency within `maxitor-plugin-sdk>=2.4,<3`. It provides `database.schema` and declares `references.version: 1`. A target type and a use are separate capabilities. A release can provide both. The core passport stays at 2 and navigation stays at 4. A plugin without reference declarations keeps its ordinary behavior on its supported formats.

| Provider evidence | Optional use | Required use |
| --- | --- | --- |
| No selected owner | Install independently. The use stays inactive. | Installation requires the provider. Expect `missing_dependency` if absent. |
| Owner has an incompatible release, contract or target type | Independent features remain available. New references are unavailable. | Resolve the incompatibility before activating the pair. |
| Compatible enabled owner with current approvals | Offer the operation subject to member and object access. | The same access checks apply. The enabled consumer also blocks disabling its required owner. |
| No direct dependency or malformed declaration | Correct the wheel. | Correct the wheel. |

The [author check](protected-references.md#check-the-releases) can compare reviewed wheel evidence with `--reference-owner`. An optional use reports `unchecked (no owner evidence)`, `compatible` or `incompatible (optional use inactive)`. The installer checks the selected versions in the organization. A compatible package can still be unavailable to this member. A declaration alone cannot authorize data access.

For an existing installation, first upgrade the core, installer, runner and SDK support for format 7. Preserve the independent event requirements. Notes 0.22.0 still needs `events >=1.4,<2`. The protection protocol itself runs independently of event delivery. Use a [controlled migration](../../packages/maxitor/tools/plugin-installer/README.md#protected-reference-maintenance) for releases with existing business data. Recheck the reverse dependency set and pending work on rollback too.

## Optional event subscriptions

A plugin can use an optional page or API without any events. To subscribe to that provider, use `passport: 6`, `sdk: 2`, `requires.maxitor: ">=4.26,<5"` and `maxitor-plugin-sdk>=2.3,<3`. Declare the mandatory `events` extension with `version: ">=1.5,<2"`. Give the provider's full ID in `events.receives[].from`. Keep `optional: true` on the plugin dependency. The dependency alone grants no event access.

**Upgrading from 4.25.** That core reads format 6 but refuses optional event sources. Upgrade the core, installer and runner together and have the platform administrator approve [events 1.5](../extensions/events/setup.md). Existing format 5 writers such as Notes can keep their public offers. A subscriber adds or changes rules by shipping a new reviewed wheel. Required subscriptions still need the core or a direct required provider.

Run the [author check](tutorial/17-depending-on-another-plugin.md) first without the optional wheel, then with its verified release in `--event-catalog`. The SDK's [`review_subscriptions`](../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/events/subscription.py) distinguishes three outcomes for each rule.

| Result | What the author learns |
| --- | --- |
| `pending` | No contract for this optional source is available yet. The project can pass local checks and run independently. |
| `compatible` | One verified release satisfies the identity, range, full selection and receiver input. It can supply the rule when enabled and authorized. |
| `incompatible` | The known release fails a check. Read the reason and fix the declaration or use a compatible release. Other valid rules can still work. |

An invalid route, an undeclared source or a missing required writer fails review even when an optional provider is absent. The combined rule must work against one release. Separate rules can activate independently. Only [current organization access](core-api.md#review-and-recover-an-event-subscription) starts delivery. No event history is replayed when access opens.

## Moving an installation to delivery

| Installation | Core tools | Plugin runtime |
| --- | --- | --- |
| Maxitor 4.22.0 | Core passport 1 and SDK `>=1.11,<2` | Keep the original tools with the old core |
| Maxitor 4.27.0 | Core passport 2 and SDK `>=2.4,<3` | Use format 7 for protected objects and uses. An event subscriber keeps its separate extension requirement. |
| Maxitor 4.26.0 | Core passport 2 and SDK `>=2.3,<3` | Use events 1.5.0 and format 6 for optional subscriptions. Keep existing required subscriptions on format 5 or 6. |
| Maxitor 4.23.0 | Core passport 2 and SDK `>=2.1,<3` | `plugin_sdk_majors: [1, 2]` admits legacy SDK 1 plugins and current SDK 2 plugins in separate environments |

The core's `sdk: 2` identifies its own runtime. It does not require every plugin to use that major. Both the `core` and `plugins` extras require the new tools. The new installer and author checks reject a format 1 core, even with no extension selected. A plugin passport, the core passport, and the graph schema have independent versions. Earlier graph formats remain readable.

1. Keep the deployed core, installer, runner and pinned dependencies together through backup. Review the new bundle as a unit using [setup](../extensions/events/setup.md).
2. Verify an existing SDK 1 plugin on passport 3 or 4. Notes 0.18.0 still works without delivery. Its old wheel cannot supply organization events.
3. For new events publish a plugin release on SDK 2 with passport 5 or 6 and the required extension range. Include the graph-derived catalog and check incoming subscriptions against actual writer wheels. A public offer grants no journal access.
4. Drain outgoing work and check [pending deliveries](../extensions/events/operations.md#changing-the-installation). A schema change requires its own verified transfer. For Event Log 1.2.0 preserve rows, history and receipts, map old item details to `fields` where present and keep missing data absent. Coordinate the receiver and extension update before approving the new digest. Existing data cannot supply previously omitted editor names.

## Requiring a core extension

An organization installs a plugin. A platform administrator selects extensions
for the entire installation. For example, a reporting plugin might need a
particular version of a shared service. The following format 4 fragment uses
`probe`, a test extension. The required plugin dependency retains its source.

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
maxitor plugin check . --core 4.29.0 --extension probe=1.1.0
```

| Supplied release | Result |
|---|---|
| No `--extension` | `extension_missing` for `probe >=1.0,<2` |
| `probe=1.0.0` or `probe=1.1.0` | Accepted |
| `probe=2.0.0` | `extension_range` with the observed version 2.0.0 |

Repeat the option for distinct extensions. Supply required event writers through [`--event-catalog`](../../packages/maxitor-plugin-sdk/README.md#checking-event-subscriptions). A missing required writer, a digest mismatch or an incompatible required release prevents acceptance. A declaration can enter the marketplace before the host activates the extension. Installation checks the active and selected extension versions again.

Use `--core-wheel <path>` when checking a different release. The wheel supplies its own version, file formats, supported plugin SDK majors and event contract. The SDK 2 tools require core passport format 2 and use the specified wheel even when the installed version matches. Review a replacement core with the new tools before provisioning. Keep the original tools for an older installation.

### Check another build

From the repository root use the current Notes project. The first check selects the installed distribution and simulates the extension Notes requires. The [isolated stand](../how-to/run-the-core-locally.md#run-a-core-extension) prepares historical target wheels under `$RUN_DIR/targets`. For your own deployment use the exact wheel from that release.

```bash
PROJECT=packages/maxitor-plugin-template
OLD="$RUN_DIR/targets/maxitor-4.21.1-py3-none-any.whl"
maxitor plugin check "$PROJECT" --core 4.29.0 --extension events=1.5.0
maxitor plugin check "$PROJECT" --core 4.21.1 --core-wheel "$OLD"
```

Expect `the plugin fits maxitor 4.29.0` followed by a refusal for 4.21.1 with `passport must be format 2`. A rejected wheel or invalid contract exits 1. Omitting the required wheel exits 2.

### Read the result in Settings

A structurally valid offer stays visible. Open its details to see the required range and active release. The organization can act on a plugin. Only a platform administrator can select extensions.

| Stage | What happens when `probe >=1.0,<2` cannot be satisfied |
| --- | --- |
| No active release | Details report that `probe >=1.0,<2` is missing. A selected update alone cannot satisfy the requirement. |
| Active 2.0.0 | Details report the incompatible installed version 2.0.0. Install stays disabled for either conflict. |
| Install, retry or enable | The plugin must fit the active set **and** any pending selection. HTTP 409 with `extension_missing` or `extension_range` leaves the prior state intact. The response distinguishes `active` from `selected`. |
| Install already queued | A successful request enters `installing`. If a later selection conflicts, the worker records `failed` with the reason before provisioning or enabling. Retry after the platform administrator restores compatibility. |
| Platform setup or startup | Every organization's `enabled` and `disabled` versions must fit. An installed 1.0.0 plugin requiring this range blocks a move to 2.0.0 even when disabled. Queued, failed and removed versions do not block setup. |

For multiple requirements supply every distinct ID. A compatible first release cannot compensate for a missing second one. Format 3 dependencies always name a plugin and its source. Format 4 permits both shapes together. It rejects duplicate extension IDs and an extension entry with a source. A plugin and an extension of the same name cannot satisfy one another's requirements. See the [installer checks](../../packages/maxitor/tools/plugin-installer/README.md#protecting-installed-plugins).
