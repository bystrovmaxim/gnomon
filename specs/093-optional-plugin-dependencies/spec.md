# Feature Specification · Optional dependencies between Maxitor plugins

**Feature Branch** `feature/issue-142-optional-plugin-dependencies`

**Created** 2026-12-18

**Status** Clarified

**Input** [Issue #142](https://github.com/bystrovmaxim/gnomon/issues/142) · Step 14.1 of [Maxitor plugins](https://github.com/bystrovmaxim/gnomon/issues/72)

A **consumer** is a plugin that can use another plugin's features while remaining useful on its own. A **provider** offers those features and controls access to its data. These roles describe a relationship between two releases. Any plugin can play either role. Only the consumer declares the dependency. It can use the provider's API on its own pages and optionally add pages under the provider's items.

**Local marketplace example for testing only.** Dashboard declares `io.github.bystrovmaxim.notes` as an optional provider. Its Overview works on its own. When the organization enables a compatible Notes release, a member expands **Notes → Release checklist** and sees **Dashboard** beside **Draft** and **Published**. The test page shows the readable item's title without its note body. Disabling Notes leaves **Dashboard → Overview** available. These names and pages belong to the test packages.

## Clarifications

### Session 2026-12-18

- Q: May a consumer call an optional provider's API without adding a page to the provider's menu? → A: Yes. A consumer may use the API alone. The provider still checks the user's permissions on every request.
- Q: What happens if a provider update removes an attachment point while its API remains compatible? → A: The update may proceed. Only the affected page and its descendants become unavailable. Authorized API calls and other valid attachments continue to work.
- Q: What happens if activating a plugin would make two optional dependencies point back to each other? → A: Maxitor rejects the activation, shows the administrator the dependency chain forming the cycle and leaves the current plugins and connections unchanged.
- Q: When should an open tab stop showing a contextual page after an administrator disables its provider? → A: Server access ends immediately. The tab replaces the page with the standard “no such page” message on the first denied page request or tree refresh that reveals the change, whichever happens first. No broadcast to open tabs is required.
- Q: Does the SDK tell a running consumer why a declared optional dependency is unavailable? → A: No. The consumer learns only whether the connection and each declared attachment are available. Only organization administrators see the reasons in the marketplace. A temporary outage still permits retry.
- Q: How many optional dependencies can one consumer release declare? → A: A release can declare zero or more optional dependencies. Each declaration belongs to exactly one consumer release. The provider is identified by its passport ID and need not be installed. Rolling back restores that release’s declarations. Maxitor checks current availability and permissions again.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Use each plugin alone and both together (Priority: P1)

As a member, I want to use either plugin on its own and open an additional page for a specific item when both plugins are available.

**Why this priority** A useful optional feature must leave the independent parts of both plugins usable.

**Independent Test** In two organizations, enable the same two releases in opposite orders. Open each first plugin alone, then enable the other and inspect the same member journey.

**Acceptance Scenarios**

1. **Given** an organization without the provider, **When** the administrator installs and enables the consumer, **Then** its own pages open and Maxitor takes no action to acquire or activate the provider.
2. **Given** the provider alone, **When** a member opens an item, **Then** the provider's own pages work independently.
3. **Given** either plugin alone, one declared page attachment and the necessary approvals, **When** the second compatible plugin becomes active, **Then** the member can open exactly one additional page under each readable item without another switch or a reinstall. Opening two different items shows the correct item each time.
4. **Given** both plugins are active, **When** the administrator disables either plugin, **Then** the other's independent pages remain usable in their original order.

---

### User Story 2 - Understand and change a connection (Priority: P1)

As an organization administrator, I want to see what a proposed change will do and why a feature is available or missing now.

**Why this priority** An administrator needs to distinguish a missing provider, an incompatible release and a temporary service interruption before taking action.

**Independent Test** Start with a disabled provider. Compare marketplace operations with their previews, including cancellation and failure. For prepared version changes on either side and rollback, compare the same decision computed before the controlled switch with the resulting marketplace state.

**Acceptance Scenarios**

1. **Given** an absent, disabled or incompatible provider, **When** the administrator inspects the consumer, **Then** the marketplace gives the corresponding reason, the consumer's independent pages work and the contextual feature is unavailable.
2. **Given** a proposal that connects or disconnects the pair, **When** the administrator reviews it, **Then** the preview identifies the affected plugins, the feature gained or lost and any required approval. Cancelling leaves the current state unchanged.
3. **Given** an incompatible pair, **When** an approved change makes the releases compatible, **Then** the contextual feature appears. Returning to the previous releases removes it. Re-enabling a compatible provider restores it once.
4. **Given** a working pair, **When** a change fails, **Then** the original releases, available pages and access decisions remain in effect. The failed proposal never becomes the current state.
5. **Given** a connection needs an existing explicit approval, **When** the second plugin becomes available without that approval, **Then** the administrator can see what is missing and the protected access stays closed.
6. **Given** a consumer using both the provider's API and a contextual page, **When** a provider update removes the page's attachment point but keeps the API compatible, **Then** the update can proceed. The marketplace identifies the unavailable page, its saved link no longer opens and authorized API calls still succeed.
7. **Given** two compatible plugins each declaring the other as optional, **When** an administrator tries to activate the second plugin, **Then** Maxitor rejects the activation, shows the chain from the first plugin to the second and back, and preserves the previous state. The same rule applies in either activation order.

---

### User Story 3 - Keep access tied to the member and item (Priority: P1)

As a member, I want links to respect the same access rules as the navigation tree, including when someone changes my access while a page is open.

**Why this priority** A contextual page crosses a plugin boundary. A saved link or a previous authorization could otherwise reveal another team's data.

**Independent Test** Use an allowed member and a denied user in two organizations on one server. Open an item, save its link, then withdraw permission or disable the provider. Repeat through an open tab, a direct request and a request made by the consumer on the user's behalf.

**Acceptance Scenarios**

1. **Given** a readable item and an active connection, **When** the member selects the entry or opens its link, **Then** both paths open the same item with the same permissions.
2. **Given** a denied user, an unreadable item or an item from another organization, **When** someone tries to reach that item through the consumer, **Then** neither navigation nor direct access reveals its data. An active connection elsewhere grants no access here.
3. **Given** an open page and previously valid credentials, **When** the relationship, membership or necessary grant is withdrawn, **Then** the server immediately denies further protected access. A fresh tree omits the unavailable entry and the saved link cannot reopen it.
4. **Given** a read-only tab, **When** a consumer attempts a change on the user's behalf, **Then** the same write restriction applies as in the provider.
5. **Given** a compatible enabled provider whose process has stopped, **When** the member opens the contextual page, **Then** the failure is temporary and retryable. The consumer's independent pages still work. Retrying after recovery uses the same provider and checks access again.
6. **Given** two tabs showing the same contextual page, **When** an administrator disables its provider and one tab requests the page's data while the other refreshes the tree first, **Then** each tab clears the page on its first indication of lost access and shows the standard “no such page” message. The tree stays usable and offers a way back to the organization root.

---

### User Story 4 - Publish an optional integration without coordinating releases (Priority: P2)

As a plugin author, I want to declare a provider, choose whether to add a page under one of its items and verify the integration without asking the provider author to release a change.

**Why this priority** A documented declaration lets the next plugin author reuse the mechanism independently.

**Independent Test** Follow the author guide with the two example packages, validate one required and one optional declaration, then try invalid declarations and a provider with a conflicting short name.

**Acceptance Scenarios**

1. **Given** an existing provider package, **When** a consumer author declares a supported range and an optional attachment to a provider item, **Then** the author can discover the effective relationship and demonstrate both states without editing the provider or adding special rules to Maxitor.
2. **Given** a supported older plugin or a dependency with no optional flag, **When** an administrator attempts an operation blocked by that required dependency today, **Then** the same operation remains blocked. This includes installing without the required plugin, enabling without an active provider and disabling a provider that an active plugin requires.
3. **Given** a malformed declaration, a duplicate dependency, a self-reference or a cycle that would become active, **When** the author validates the package or the administrator previews the affected set, **Then** the error identifies the conflict before any state changes.
4. **Given** a package with the expected short name and a different identity, **When** it is enabled, **Then** no page or request intended for the declared provider goes to the other package.
5. **Given** an optional relationship, **When** the consumer also declares a subscription through it, **Then** validation rejects that subscription. The optional relationship alone cannot be used to read the organization journal, query provider tables or prevent an item from being deleted.
6. **Given** a declared optional provider with no page attachment, **When** the consumer requests an item title through the provider's API, **Then** an authorized member receives the title, a denied user receives no item data and the provider's menu stays unchanged.
7. **Given** an enabled provider absent from the consumer's passport, **When** the consumer requests a connection, tries to call its API or attaches a page to it, **Then** Maxitor grants no connection, refuses the call and rejects the undeclared attachment even if the user can open the provider directly.
8. **Given** a declared optional dependency, **When** the provider is absent, disabled, incompatible or lacks a required approval, **Then** the running consumer sees the same unavailable result in all four cases while the administrator sees the specific reason in the marketplace. If only an attachment is missing, the connection remains available and that attachment is unavailable.

### Edge Cases

- A missing optional parent can have children and grandchildren. The whole unavailable branch disappears. Other roots, siblings and attachments that have their own valid parents retain their order.
- A provider may lack a declared attachment point or the item context it needs. Only that page and its descendants become unavailable. Other valid attachments and authorized calls to a compatible API continue to work. A malformed declaration in the consumer is a validation error.
- Two administrators change opposite sides at once. The final result must match one complete ordering of the changes. A stale preview cannot authorize a different change.
- Removing a provider and installing another package with its short name cannot restore old access. Reconnection requires the declared identity, current releases and current permissions.
- A declared optional dependency cannot stand in for an event subscription, access to a different plugin through the provider or approval to read the organization journal.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001** Each consumer release MUST explicitly list every direct plugin dependency in its passport by full package identity and accepted version range. The author MUST mark each optional dependency with `optional: true`, including one used only for API calls. The provider needs no list of consumers. Installation alone MUST NOT make an undeclared plugin available to the consumer.
- **FR-002** Maxitor MUST preserve all currently supported passport and navigation formats. An omitted or false optional flag MUST retain required behavior, including installation prerequisites, activation checks and protection against disabling a provider needed by an active required consumer.
- **FR-003** The SDK for plugin authors and the marketplace MUST reject malformed declarations, invalid ranges, duplicate names or identities, contradictory required and optional entries and self-dependencies consistently. Maxitor MUST reject any activation or release change that would create an active dependency cycle, including one made entirely of optional dependencies. The administrator MUST see the chain of plugins forming the cycle. The previous releases, enabled states and connections MUST remain unchanged. Equivalent inputs in different orders MUST give the same result.
- **FR-004** An optional declaration MUST NOT download, install, enable or keep a provider enabled. Either plugin MUST remain usable independently when its own required prerequisites are met. A consumer MUST keep other Maxitor plugins out of its Python dependencies. Maxitor MUST accept a valid optional declaration without a source locator and MUST NOT guess a distribution name from a passport ID or short name.
- **FR-005** Maxitor MUST determine each direct connection per organization from both selected releases, their enabled state, the declared identity and range, and compatible API contracts. Once the proposed activation passes the dependency checks in FR-003, the second compatible activation MUST connect the pair automatically subject to existing grants and approvals. A declared connection MUST support authorized API calls with or without a navigation attachment. All access checks in FR-010 and FR-011 still apply.
- **FR-006** For commands it offers, the marketplace MUST preview gains and losses of connections and attached pages. A controlled release switch or return to a previous release MUST use the same calculation internally. It MUST show the administrator the current state and distinguish absence, disabled status, release or API incompatibility and outstanding approval. If a page loses its attachment point, it MUST explain why that page is unavailable while showing the compatible connection as active. A preview MUST NOT grant access or require a new connection switch. If an explicit approval installs or enables a release, its existing confirmation MUST cover those same effects. Revocation MUST end access immediately for the selected grant.
- **FR-007** Maxitor MUST reassess the relationship when either side is installed, enabled, disabled, updated, rolled back or removed. The organization MUST see the new plugin state and its effect on the connection together. Conflicting proposals MUST be checked against the latest state. Failure or cancellation MUST preserve the last successful result. A final installation check MUST detect revocation or replacement of a relevant approval since confirmation, without granting the installer access to private approval records.
- **FR-008** The marketplace, activation, plugin discovery through the SDK, navigation tree, panel opens and gateway MUST use the same effective relationship for the same organization and releases. For a running consumer the SDK MUST expose only availability for its declared connection and each declared attachment. It MUST NOT disclose diagnostic reasons, installed versions or other plugins in the organization. Detailed runtime reasons belong only in the organization administrator's marketplace view. A positive discovery result alone MUST NOT authorize an operation or expand any existing grant.
- **FR-009** Maxitor MUST resolve a short name only to its declared package identity, check each attachment against an available provider and pass the selected item's context. A missing target MUST hide only that branch and its descendants and prevent opening them by link. Its absence alone MUST NOT block the update or interrupt authorized API calls. Restoring it MUST produce exactly one entry per eligible parent.
- **FR-010** Maxitor MUST enforce current direct dependencies on the server for panel opens, deep links, delegated calls and gateway credential exchange. Every access MUST preserve organization, actor, session, role, object permissions, grants, approvals and the originating tab's write restrictions. Neither an indirect relationship nor a hidden entry grants access. For a cross-plugin `panel.open`, the server MUST identify the source plugin from the authenticated tab's current authorized page. A missing or stale tab cannot initiate a cross-plugin open. A member opening a saved link receives a separate page and item authorization check.
- **FR-011** The server MUST enforce revocation immediately, rechecking the relationship and authorization on each protected request, including requests with earlier credentials. A denied operation MUST reveal no protected content and make no change. When a page request or tree refresh first confirms loss of access to the open contextual page, the panel MUST replace its content with the [standard “no such page” message](../077-core-frame/spec.md#edge-cases). No immediate notification to other tabs is required. Recovery MUST use current authorization.
- **FR-012** A stopped compatible provider MUST return a retryable failure for an otherwise permitted request. It MUST NOT change the selected connection, cause fallback to another source or interrupt the consumer's independent features.
- **FR-013** An optional declaration MUST confer no subscription rights, organization journal access, direct table access or protected object references. Validation MUST reject attempts to subscribe through an optional relationship in this release.
- **FR-014** The local marketplace MUST demonstrate the behavior with the two independently packaged examples above. The core and SDK MUST apply the same rules to any declared pair without special cases for package identities, menu names or page contents.
- **FR-015** Before implementing the new test consumer, the maintainer MUST review an interactive mockup in this feature directory using the current Maxitor panel and design system. It MUST show the overview, marketplace decision and item journey, including keyboard and phone use, first entry, long titles, loading, empty, denied, read-only, unavailable and retry states. Each command MUST identify its owner and existing action or missing capability.
- **FR-016** Plugin authors MUST receive a versioned declaration schema, SDK validation guidance and migration examples showing a dependency kept required and one made optional. The [plugin concept](../../docs/plugins/concept.md), [tutorial](../../docs/plugins/tutorial/index.md), [Core API](../../docs/plugins/core-api.md) and [responsibilities](../../docs/plugins/responsibilities.md) MUST explain the working example, availability, failure handling and who authorizes access.

### Key Entities

- **Dependency declaration** records what one consumer release expects from a specific provider, which releases it accepts and whether it can operate without the provider.
- **Organization connection** records whether a declared provider is available to the consumer in one organization and which of its requested page attachments are available. Process health and an individual member's permissions are separate facts.
- **Contextual page** belongs to the consumer and opens under a specific provider item. The provider remains responsible for deciding whether the member can read that item.
- **Marketplace proposal** describes the current and proposed connections, their effects on visible features and any approvals needed for a change.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001** Both installation orders succeed in two organizations on one server. Each first plugin works alone. For one attached page and two readable provider items the member sees exactly one contextual entry per item and each opens the right item. There are zero automatic provider installations, activations or additional connection switches.
- **SC-002** For install, retry, enable and disable, the outcome matches the confirmed marketplace preview. For installation or activation through an approval dialog, the outcome matches that dialog's reviewed effects. For a prepared update or rollback on either side, the outcome matches the effects recorded before the controlled switch. The marketplace shows the resulting state in both cases. Absence, disablement, incompatibility and missing approval yield four distinct explanations for the administrator and one identical unavailable result for the consumer. A missing target alone leaves the API available and marks only the affected attachment unavailable. Members can open only permitted pages. Removing one target leaves zero working links to that branch, preserves all other valid branches and lets the same authorized API request succeed before and after the update.
- **SC-003** A failed change on either side and a cancelled proposal leave all previously working pages and permissions intact. Two competing changes produce one consistent result. Loss of either installation leaves no usable stale connection.
- **SC-004** For an allowed and a denied user across both organizations, every permitted path opens the intended item. With no page attached to the provider, an authorized request returns the expected item title, a denied request returns no item data and the provider's tree gains zero entries. Tests of wrong organization, wrong item, revoked access, stale credentials, undeclared or indirect access and read-only writes yield zero unauthorized disclosures or changes, including the first attempt after revocation. Whether the page request or the tree refresh comes first, no protected page content remains visible after that first response and no manual reload is needed. A forged source, stale view or unrelated tab cannot open another plugin through the panel, even when the member can visit the destination directly.
- **SC-005** During a provider interruption the consumer's independent pages remain usable, the member gets a retry option and no other source serves the request. After recovery a permitted retry succeeds without reinstalling either plugin.
- **SC-006** All supported older examples retain their prior required dependency outcomes. Every invalid declaration is rejected consistently. For a two-plugin optional cycle in either activation order and a longer cycle combining required and optional dependencies, the administrator sees the full cycle and zero changes to active plugins or connections. An undeclared provider or a short-name collision grants zero connections. Substituting other valid package identities in the same declarations and test data yields the same decisions. Optional declarations grant none of the four additional rights listed in FR-013.
- **SC-007** The maintainer can walk the reviewed mockup and repeat both journeys with the packaged examples in the local marketplace. An author following the published example can validate both migration cases and reproduce the connected and independent states without a provider change or any example-specific core rule.

## Assumptions

- The demonstration reuses an existing provider package and its item pages. The new test consumer needs no new permission model or production reporting features. Existing required plugin and core extension prerequisites remain in force.
- This issue observes release changes and loss of an installation through the existing lifecycle. Building a general update interface and performing [physical removal](https://github.com/bystrovmaxim/gnomon/issues/94) are outside this increment.
- [Optional event subscriptions and pending deliveries](https://github.com/bystrovmaxim/gnomon/issues/143) and [protected references](https://github.com/bystrovmaxim/gnomon/issues/140) have separate work. [Container Graphs](https://github.com/bystrovmaxim/gnomon/issues/77) requires Landscape. [Graph Preview](https://github.com/bystrovmaxim/gnomon/issues/148) is independent. Sharing the diagram library creates no runtime dependency between them.
