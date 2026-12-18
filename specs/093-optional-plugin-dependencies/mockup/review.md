# Optional plugins · Walkthrough review

**Approved by the maintainer on 18 December 2026.** T037 is complete. The first compact dialog was declined because it left out important information. The maintainer approved the revised single view after reviewing it in the local walkthrough.

Keep Installed and Marketplace cards compact. The plugin name and **Details** open the same view with its name, version, status and origin. Group purpose, pages, requirements, optional connections in both directions, access and incoming events together. Keep organization, installation, package identity and database information in a separate column that follows the main content on narrow screens. Show the known values directly. Never require a second disclosure. Effects of a proposed command remain visible during confirmation.

## Try it

Open [index.html](index.html) in this checkout. It reads local styles and runs without a server, build, account or database. The bottom strip belongs to the prototype. Choose a scenario to start over or use Reset. Reloading starts from that scenario's saved example. Atlas, its members, installations, roles, item keys and failures are fixtures. All commands run in the current document.

1. Start in Installed. Choose **Enable** on Notes. The preview shows which connection and which page Atlas gains. Cancel once, check that Notes stays disabled, reopen the review and confirm.
2. Use the back arrow in the sidebar to return to the root. On a phone, first open the navigation menu. Enter **Notes**, expand **Release checklist** and open **Dashboard** after Draft and Published. Repeat for **Project plan**. The two addresses end in `/dashboard/items/r-17` and `/dashboard/items/p-29`. Each frame shows its own title. The prototype contains no note bodies.
3. Go back to the root and open **Dashboard**. Overview opens first. Return to **Settings → Plugins**. Disable Notes, check the losses, then try the old item address using browser Back. Overview still opens. Enable Notes and check that each item gets one page. Disabling Dashboard leaves Draft and Published available.
4. Select **Start with no plugins**. Install Dashboard first, then Notes. Reset and reverse the order. No optional provider is installed implicitly. The two example items are preloaded when Notes is enabled. The live stand will use ordinary item creation.
5. Select **Hidden consumers**. The search for `publish` leaves one card. Disabling Notes must list both Dashboard and Weekly report. Cancel and clear search. Select **Page target missing** and open **Dashboard → Details** to see API access survive the loss of a page. **Open page loses access** lets you withdraw permission while the frame is visible.
6. Try the approval, failed installation, stopped service and changed review scenarios. Review consent before confirming. A rejected change preserves the selection. Retry of an installation goes through review again. Retry of an authorized read goes back to the same item.

The review uses the journeys from the [marketplace prototype](../../073-plugin-marketplace/mockup/index.html), the current frame and administration styles, and the panel and token packages. Dashboard and Notes are the local test pair. Weekly report, the extra declarations for Event Log, the cycle and alternate Notes contracts are synthetic examples. They add no dependencies to those packages. The example journal is a consumer. No plugin receives delegated journal access.

## Commands and ownership

The table maps interactions to the application. A planned action is a missing capability, not a working endpoint in this walkthrough.

| Interaction | Owner and action | Frame or panel hook | Permission and failure |
| --- | --- | --- | --- |
| Installed, Marketplace, search, clear | Core `ListPluginsAction` through `listPlugins` | `useAdministrationLayers`, `PanelPage.layers`, panel query and router | Atlas administrator. Default to Installed. Preserve `?tab=market` and search. Keep empty, loading and filtered results distinct. |
| Open a plugin description, cancel | Core `PluginDetailsAction` through `pluginDetails`, single description dialog | `PluginsPage`, administration dialog, Escape and focus return | Administrator in this organization. No mutation on preview, close or refusal. No private offers from another organization. |
| Review a change, review again | Core `PreviewPluginChangeAction` planned in T042, using connection resolution | Tab-bound server action in T044 and the existing dialog | Administrator with a writable tab. Show the selected version, required blockers, both directions, pages and outstanding consent. Require a fresh review after a stale response. |
| Install, install a prerequisite, retry installation | Core `RequestInstallAction` or `RetryInstallAction`, then `DeployAndInstallAction` | `changePlugin`, Installed progress and refreshed parent tree | Administrator. Required installation order, extension compatibility and cycles can block a command. A disabled required plugin can allow queueing but blocks final activation. Failure exposes no new page. |
| Enable or disable | Core `EnablePluginAction` and `DisablePluginAction` | `changePlugin` in the bound tab, refresh from `AdminFrame` after commit | Administrator. Preserve `needed_by`. A stale proof, revoked authority or refused change leaves the previous selection intact. |
| Drop a failed attempt | Core `DropFailedInstallAction` | Existing Drop command in Installed | Administrator, failed attempt only. No command deletes an installed plugin. |
| Approve, approve and install or enable, renew, withdraw | Core `PluginDetailsAction` for the grant review, `GrantJournalAction` or `RevokeJournalAction` for the decision | `JournalAccess`, `grantJournal`, `revokeJournal` | Administrator, writable tab and release-specific confirmation. Show scope, sources and losses. Never substitute ordinary review for consent. Reject stale decisions and refresh the tree after commit. |
| Sidebar, Back, enter, expand, select Draft or Published | Core frame tree and Notes `list_items` | `Tree`, entered levels, `notes:item` expansion and browser history | Member. Only readable keys. Failure to list items cannot authorize a page. Existing Notes screens are represented by their titles here. |
| Enter Dashboard, open an item or use a direct link | Core `ReadMemberPageAction` and `CheckPluginPageAction`. Dashboard `ReadItemAction` and provider gateway planned in T046 | `PageFrame`, Overview and the order-120 item child, `item_id` scope | Member with current access. No item read for Overview. Match the exact authorized key for an item. A missing or forbidden item leads to the same 404. |
| Lose the current page, return to the root, retry a read | Core rechecks the current page. Dashboard retries the original read | `usePageUnavailable`, `panel.pageUnavailable`, tree refresh and `NoSuchPage` | A confirmed denial clears frame, title, selection and history controls. A stopped process retains the connection. Retry must recheck permission. |
| Earlier moment, Now, Follow and stop following | Core frame, existing administration history and presence | Moment pill, `ComparedFrames`, read-only state and Follow | Current permissions apply. Earlier views and Follow prevent writes. The walkthrough models one earlier moment and one follower. Dashboard adds no history or room protocol. |
| Preview selector, fault triggers, reset | Local walkthrough only | Outside the frame | No server command or credentials. |

## Review checks

On 2026-12-18, checked the standalone walkthrough in Chrome at 1366 × 834, 390 × 800 and 320 × 800. The 35 scenarios covered both install orders, details and confirmation dialogs, approvals and withdrawal, dependency blockers, search, cancellation, Retry and denial. Inspected the nested pages, sidebar, long titles, mobile dialogs and scroll areas. Checked direct addresses, browser Back and Forward, keyboard layer changes, Enter, Escape, restored focus, history and Follow locks. No horizontal overflow or script error was detected in the checked states.

Four separate in-memory mutations filtered the affected consumers, ignored a missing attachment, retained a denied page and enabled consent without a check. Each mutation failed its corresponding assertion alone. All four original checks passed after removing the overrides. The repository icon and status disk checks and the generated markup check passed.

From the repository root, `node specs/093-optional-plugin-dependencies/mockup/refresh.mjs` verifies the embedded production markup against the current web dependencies. Use `--write` to refresh after changes. The tree and status checks are `node scripts/sync-mockup-icons.mjs` and `node scripts/sync-status-disks.mjs`.

After the revisions, focused checks covered compact cards, single-level descriptions, release facts, installation state, event scope and confirmation effects. Inspected Notes in both lists, the Dashboard description, a long plugin name and the enable preview on desktop and phone layouts. The descriptive examples belong to the fixtures. The implementation can use the existing package metadata.

## Scope of the decision

Review the presentation, effects and journeys. The shell and dialogs simulate the host. Nested pages use local frames. This check cannot establish real server authority, database rollback, process recovery, history synchronization or Follow transport. The read-only preview, bound proofs, parent refresh, plugin wheel and stand verification belong to the implementation tasks after review. No new shared widget, role, connection toggle, automatic installation, release switch or deployment control is proposed.
