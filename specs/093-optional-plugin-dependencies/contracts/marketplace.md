# Contract · Marketplace, activation and demonstration

[Data model](../data-model.md) · [Author contract](passport.md) · [Access contract](access.md)

## Review in the existing marketplace

Keep Installed as the first tab and preserve direct links to Marketplace. Use [PluginsPage](../../../packages/maxitor/maxitor-core/web/components/PluginsPage.tsx), its existing review dialogs and the current [server actions](../../../packages/maxitor/maxitor-core/web/app/plugins.ts). The organization administrator sees three separate groups when present.

| Group | Behavior |
| --- | --- |
| Required plugins | Existing blockers, installation order and `needed_by` checks. |
| Required extensions | Existing compatibility indicators and selected profile checks. |
| Optional plugins | Current connection, affected pages, preview of gains and losses and a reason for unavailability. No automatic installation or connection switch. |

Keep `dependencies` and `depends_on` required-only in the existing admin responses. Add `optional_dependencies` to details and installed or offered entries. Each row identifies the declared provider, accepted range, current or proposed availability and reason, plus affected attachment IDs and their own outcomes. Show names and useful actions first. Put package IDs, ranges and technical details in existing details disclosure. Distinguish an inactive provider from a missing page on an otherwise active connection. Never reveal a different organization's private catalog.

Propose `POST /api/v1/plugins/preview` for the administrator's existing install, retry, enable and disable commands. Input includes `code`, `passport_id` and `operation`. Select the candidate on the server following existing offer and installation rules. Return the exact candidate, required blockers, affected relationships in both directions, affected pages, any outstanding approvals and an opaque review proof. Each effect identifies consumer and provider and contains before and after availability. Include the effect on other consumers when the administrator acts on the provider. Load the whole relevant organization even if the page is filtered or paginated.

**Approval commands.** Keep the existing approval dialog and command for a release that requires explicit consent. Its preview includes the same connection and page effects in both directions as a normal installation, retry, activation or renewal. Compute them with the proposed consent before persisting anything. Extend the existing signed grant review with the operation, exact installation and release, current grant generation or absence, selection periods and canonical effects. Bind it to the administrator, session, organization and writable tab. A regular preview can never substitute for consent.

On grant, recheck the complete review under the lifecycle guards before inserting an installation or changing a grant. Apply both together. Refuse stale consent with `409` and no writes. For a queued installation use the new grant and the same change time at the start of the attempt. On revocation show the losses, verify the selected installation, digest and current generation, and recompute under the guards. An old request cannot revoke a replacement grant. A change to an unrelated dependency cannot postpone withdrawal of the selected grant. Refresh navigation after commit.

## Confirmation and activation

1. Preview is read-only. Reuse the signed review pattern in [PluginTokensController](../../../packages/maxitor/maxitor-core/maxitor/core/plugins/plugin_tokens.py) with a separate purpose. Bind the proof to the administrator, session, organization, command, exact release and digest, relevant selection periods, approvals and sorted effects. A preview cannot grant access. Keep existing explicit approval flows intact.
2. Extend the four standard command inputs with an optional review proof. For changes involving optional connections, insist on the current review. Preserve existing calls without optional effects. Recompute under the existing deployment guard, exclusive organization lifecycle guard and organization lock. Reauthorize the administrator and writable tab. A changed effect or stale proof gives `409` and a fresh review before any mutation. Cancelling has no effect. Keep the existing refusal for a required blocker.
3. Apply the candidate by exact identity, replacing either side when necessary. Include installed users of the candidate, independent of installation order. Validate release compatibility, existing approvals, active cycles and the proposed tree. An unavailable optional target is an explanation. A malformed declaration or active cycle blocks the transition. Preserve direct journal delegation restrictions regardless of any approval.
4. An install or retry enters `installing`. Keep the build outside the organization lock. Under the final deployment transaction and guards, use the opening time of the current `installing` history period as the confirmation boundary. Compare the relevant selection and effect set there with the proposed activation now, substituting the pinned candidate in both. Include incoming connections from consumers installed during the build. For relevant protected selections compare the [approval facts](../data-model.md#approval-checks-during-installation) on the same connection. Reject a different generation even if access was restored. Keep the final database guard. Never accept changed effects or an unverifiable prior selection. Fail that attempt with a reviewable reason and require a fresh preview on retry.
5. Keep the distinction between queueing with a required provider installed but disabled and actually enabling the consumer. Final activation needs enabled required providers. A failed deployment rolls back the new selection, history and derived effects together. Preserve the usual failure record, cleanup and retry behavior. A retry starts a new period.
6. Reuse [controlled handover](../../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/controlled_handover_action.py) for prepared switches. At preparation compute the same before and after effects for the pinned source, target and digest. Retain them in the private operation context. Under the final guards recompute and compare before copying or selecting. Refuse a changed plan. Compare the committed state with those effects and the refreshed administrative view. This path adds no marketplace command. Preserve the expected source, digest, pause, pending-event checks, approval and resume on failure. Do not expose an installer capability to the browser. Returning to a previous prepared release creates a fresh selection period. Observe removal as loss of selection. Physical deletion belongs to #94.
7. Refresh the parent organization tree on a committed marketplace change, including a release-only or approval change. An independent tab follows the [open-page rule](access.md#page-access). A stopped process leaves the relationship in place. Retry must check authority again.

## Local demonstration

Only this example depends on specific plugin names. Keep both wheels on the local stand. The marketplace offers them for manual installation.

| Package | Responsibility |
| --- | --- |
| Existing `maxitor-plugin-template` | Notes 0.21.0, `io.github.bystrovmaxim.notes`. Keep its passport, permissions, schema and public actions unchanged. Its existing events extension remains required. |
| New `packages/maxitor-plugin-dashboard/` | A small SDK 2 consumer with its own wheel, passport 6, navigation 4, panel, typed AOA backend and graph. Bind `name: notes` and `version: ">=0.21,<1"` as optional. Keep its overview independent of every provider. |

Use `Dashboard → Overview` as the first page on entry. Declare one additional page under `notes:item` after Draft and Published, with order 120, inheriting `item_id`. The path `/w/{code}/dashboard/items/{item_id}` opens the selected readable item's title. Preserve the standard frame, time and write constraints. No note text, business tables, new history, subscriptions or separate controls for this test.

The consumer action reads through a declared gateway resource. Follow the provider's `GET /p/notes/api/{code}/lists/list_items` using the authorized member, `limit=200` and `next` as the following `after`. Match the exact key across pages. Expose just the selected title and key. Respect the current grant even when viewing history. Missing and forbidden keys have the same outcome. The ordinary provider lists all organization items for members, so use a restricted in-memory provider in tests for per-object denial.

Add the wheel to the workspace, package checks, graph registry and [local offers](../../../scripts/core_stand_events.py). Verify normal publication and installation independently. Leave deployment profiles, existing plugin selections and production catalogs untouched.

## Design review before the new plugin

Create the interactive mockup in `specs/093-optional-plugin-dependencies/mockup/` during implementation. Review it with the maintainer before implementing the consumer or the associated marketplace screens. Reuse the [marketplace prototype](../../073-plugin-marketplace/mockup/index.html) for journeys and the current frame, `@maxitor/panel`, `@maxitor/tokens` and production icons for appearance.

Walk both installation orders, an independent overview, two items, all relevant confirmation dialogs, lost attachments, missing approval, disablement, refusal and Retry. Check each named screen and nested frame on desktop and phone, with keyboard, long names, loading, empty and read-only states. Check Back, direct links, time and Follow where supported. Record each command's owner, action, navigation or panel hook, permission and failure behavior. Surface any missing shared capability before implementing that flow. Use the same review for additional screens.
