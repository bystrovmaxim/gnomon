# How people move through Maxitor

This page describes proposed interactions. The [earlier prototype](mockup/index.html) records the first exploration. Screens 3.2, 4.3, 4.4 and 4.7 illustrate the landscape, product context, containers and interfaces. Use the [current model](data-model.md) for access, ownership, grouping and sources. The prototype predates these decisions.

The existing viewer can [display this model](data-model.md#how-to-build-and-view-the-graph) today. The catalog screens below require their own design review before implementation. Use the core canvas, panel, controls, icons, change marks and timeline. Review desktop and phone layouts with the maintainer.

## Two clients in one studio

1. A studio has a North boundary and a South boundary even before it installs a business plugin. Both may have a Sales function. Only a function in North can be selected for a North system.
2. The core already distinguishes accounts, organizations, memberships and administrator rights. A second sign-in for a blocked membership cannot restore entry. The account's membership in another organization still works.
3. Under the [proposed access rules](https://github.com/bystrovmaxim/gnomon/issues/16), North is open to active studio members. South is closed. A member can enter South only with an explicit South grant. Opening a saved URL, an old moment or Follow checks access again.
4. An active owner manages South's access from its card. With no active owner, an administrator can manage grants and appoint an owner from administration. The administrator can see management details such as name, owner and grants without reading closed content. They need a grant to open the catalog themselves.

## Where people work

| Scope | Frequent task | Route |
| --- | --- | --- |
| Organization | Switch client or administer users | Choose an authorized boundary or open Settings |
| Boundary | Arrange functions, find systems and follow integrations | Backbone, Landscape C1 and the system list |
| Product | Inspect context and see what belongs to the product | C1 context, C2 diagram, interfaces and containers |
| Container | Inspect ownership and sources, then open a graph if available | Container card and the installed viewer |
| Future Story Map | Work out a story and follow a plan step to its container | One boundary map filtered by product |

People can spend a session inside a single product. Put its neighboring systems and frequent views within reach and keep the path back to the starting point.

### Navigation and canvas

- Restore the last accessible organization and page at Now. Invitations and inaccessible destinations can take the user to the organization chooser.
- Use the path Organization / Boundary / Product / Container for context. A path segment switches to a peer. If Booking opens Authorization, show Platform as its owner. Back returns to Booking.
- Search within the permitted boundary with ⌘K. Offer pinned, recent and assigned records, a searchable list with totals, filters, sorting, saved views and pages for large catalogs. Hide inaccessible results and counts.
- The left tree names the view. Container Graphs can add its branch with the map, ERD, use cases, events and lifecycles. Without a viewer the source card remains useful. Hide unavailable diagram actions.
- Place all content, including tables and empty states, on the canvas. Drag to move, use the wheel to zoom and fit to see the whole view. Keep controls fixed as the canvas moves.
- Tabs at the top center choose a view such as Diagram, Interfaces or Containers. Omit tabs for a single view. The upper-left filter narrows the data. Use collapsible sections with icons and dim inactive rows. Keep zoom at lower left and the legend at lower right. Preserve the camera when filtering.
- Let readers switch from a diagram to its list to inspect many systems or interfaces. Keep the current selection when it remains visible.

## Backbone and Landscape

**Assign a person.** Give Finance to Ivan. He can lose access to this boundary later. Deny him entry immediately and let authorized readers see his name, history and lack of access. Restoring access clears that indication. Replacing him changes the assignment. Clearing it shows a vacancy. All four operations preserve the function's position and its roles for Payments and the bank.

**Group an empty portal.** Put Sales before Customer Support in Backbone. Create a portal funded by Sales with no containers or stories. Select Customer Support and Sales as the functions it serves. C1 shows the same portal first under Sales and then under Customer Support. Reordering Backbone reorders the groups. Changing the funder to Finance leaves both groups intact. Clear both selections and the portal appears ungrouped. Apply the same grouping rule to the bank regardless of who manages the integration.

**Trace a call.** The product context puts the portal at the center. Follow Booking to the login interface on Authorization, then to Platform. Payment service reaches the same interface and also calls the bank entry. C1 summarizes dependencies from consumers to publishers. Counts describe interface uses, never observed traffic. Multiple appearances in groups refer to one system.

### Interfaces at C2

Inside a product frame show only its own containers. Collapse neighboring systems to the relevant ports and reveal details on demand. Place clients, services, data and neighbors from left to right. Draw incoming and outgoing calls distinctly. Each line ends at a named port with its protocol. Show its consumer count and distinguish unused ports.

Filter by usage, protocol and publisher location. Offer expand and collapse for neighbors. The portal frame contains Booking. Platform's Authorization stays outside even while the user is following a call. The bank shows exactly one entry point.

### Register and edit

- Choose a single owning system in this boundary for a container. The system holds the business relationships. An internal container may also name a responsible person.
- Allow a project, graph address and service in [any combination](catalog-filling.md#container-sources). Explain when history still needs the branch or file. Each destination can be edited separately.
- A graph can supply read-only interfaces and integration evidence. Keep internal containers usable while this information is missing. External interfaces can be entered by hand.
- On a blocked deletion, explain the uses the reader may see and where to resolve them. Moving the last container leaves its old product in place. A bank and its entry are removed together. See [all blockers](data-model.md#editing-and-deletion).

## Time track

The core owns Now. A catalog view would count changes to its records and relationships in the open interval. Zoom the scale from hours to months. Select a bar to list changes, then select a change to inspect the moment. Keep the selected moment across layers.

The proposed [graph history](https://github.com/bystrovmaxim/gnomon/issues/84) uses the same controls. Graph changes supply counts, and pull requests or merge requests can mark milestones. A catalog revision and a code revision answer different questions. Offer the matching graph for a date without silently replacing a separately selected graph or treating a live version as repository history.

### Comparing two moments

Screens 9.1–9.7 explore the comparison. Choose A and B on one track with B initially at Now. Show the union by stable identifier with the standard added, removed and changed indicators. A moved card leaves an outline at its previous position. Show the author, time and previous and current values on selection. A Changes filter narrows the result. If the view is unchanged, say so and keep its normal appearance. Past moments and comparisons are read-only.

## Administration

The core manages users and invitations in Settings. Administrators can inspect member status and apply allowed transitions. Explain why the last active administrator cannot be blocked or demoted. Ordinary members can invite another ordinary member from the account menu when policy permits.

For boundary management, open the same proposed access card from administration and from inside a boundary. Explain who can change each setting. A business assignment never grants entry.

## Editing and collaboration

Edit the current record in place. Show who made each accepted change and when. A proposed Undo action would check current permissions and dependencies before recording a new change. The core supplies presence and Follow. The follower's own authorization applies even when changing layers. Stop following at an inaccessible destination and keep closed data private. No separate room creation is required.

The [Story Map proposal](https://github.com/bystrovmaxim/gnomon/issues/38) remains outside the current rollout. A story would open on the right so the team can still see the map. Add a card in a stage and release slice, drag it to change placement and edit the plan in the panel. Mark concurrent editors. Let a team review suggested steps individually and record only the accepted work. The product view filters this map without making a second copy.

The earlier prototype leaves some comparison filters and C1 change marks unexplored. Revisit those states during the relevant design reviews.
