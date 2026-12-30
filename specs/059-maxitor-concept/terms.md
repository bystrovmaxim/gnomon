# Maxitor terms

Use these names when reading the [model](data-model.md) and [examples](catalog-filling.md). The first section describes the core. The following sections describe the proposed catalog and [later work](epics.md).

## Organization and identity

**Account** — a person's identity on the platform. One or more sign-ins lead to the same account. Each organization can have at most one user for that account.

**Organization** — an isolated workspace with its own code, members and settings. A studio can keep two clients in separate boundaries of one workspace. A person working for both the studio and another organization has two separate memberships.

**User** — the account's membership in one organization. Name, job title, administrator status and blocking belong to this membership. A **Person** in C4 describes someone using a product, such as a customer booking a visit. That person need never sign in to Maxitor.

**Organization administrator** — a member who manages users, administrator status, invitations and invitation policy. The creator is the first administrator. The last active administrator cannot be blocked or demoted.

**User lifecycle** — a member starts active and can be blocked and reactivated. Blocking applies from the next request in this organization. The declared terminal state `removed` has no user removal action.

**Invitation** — an offer to join sent to an email address. A recipient signs in with that address to accept or decline. Only acceptance creates a membership. A pending invitation can be resent, withdrawn or expire. See [the invitation specification](../086-sign-in-and-invitation/spec.md).

**Who may invite** — the organization's choice between allowing all users to invite ordinary members and reserving invitations for administrators. Only administrators can invite another administrator. Restricting invitations withdraws outstanding ones issued by ordinary users.

**Last place** — the organization and page saved for the account. Returning opens the current view at Now. A pending invitation or an unavailable destination can lead to the organization chooser.

## Boundaries and responsibility

**Boundary** — the area a team chooses to work on. This is the enterprise boundary on a C4 System Landscape diagram. It may encompass a customer's enterprise, a division, a process, a product or a team. It belongs to one organization, has no type or parent and can exist before installing plugins. The core records its identity, organization and associated users. Each client has separate records even when both use the same bank.

**Boundary access** — the policy proposed in [#16](https://github.com/bystrovmaxim/gnomon/issues/16). Only active members of that organization qualify. An open boundary admits them all. A closed one requires an explicit grant for that boundary. The owner manages grants and openness. Only in the absence of an active owner may an administrator manage grants and appoint an owner. Reading closed content still requires a grant.

**Backbone** — the plugin that keeps an ordered list of functions per boundary. It works with the core alone. Landscape and Story Map can each refer to that list.

**Business function** — a part of the business, such as Sales, Finance or Customer Support. The earlier label “business area” and the class `BusinessAreaCoreEntity` refer to the same concept. A function has a name, an integer position starting at zero and optionally a responsible user. A code domain describes software and has no implied business function.

**Personal assignment** — an optional reference to one user of the same organization. It identifies the person accountable for a function, product, internal container, stage, slice or story. Revoking Ivan's access leaves his assignment and its history visible to authorized readers with an indication that he lacks access. Clearing the assignment leaves a vacancy. Neither operation changes funding or gives access.

**System responsibility** — the single function that funds a digital product or manages an external integration. For example, Finance funds Payments and manages the bank integration. The assignment of a person to Finance is a separate decision.

**Functions served** — zero or more functions that the system automates or supports, chosen explicitly in its boundary. They determine the groups on the landscape in Backbone order, even before containers and stories exist. A funding function can also be selected here. Each use has its own protection.

## Systems and interfaces

**Software system** — the C4 level at which users recognize a product or external partner. It belongs to one boundary and has exactly one of the following kinds.

**Digital product** — a system the team develops to deliver value. It may start with no containers. The portal can serve Sales and Customer Support while Finance pays for it.

**External system** — a partner's system represented by a single entry container. The team records its public interfaces in the boundary where it is used. It models no internal structure or personal owner for the partner.

**Container** — a running part such as an application, service, database or queue. Its links to a GitHub or GitLab project, a separate graph and a running service are independent and optional for both an internal container and an external entry point.

**Container ownership** — the one system in the same boundary to which a container belongs. Follow `software_system` to find it. The optional `owner` of an internal container identifies a person. Funding and service to functions are recorded on the system.

**Interface** — related endpoints published by one container over one protocol. HTTP and MCP versions are separate interfaces. An interface may have zero or more consuming containers.

**Container link** — a consumer's use of a published interface. Booking and Payment service both use Authorization, which belongs to Platform. Following the consumer and publisher to their systems yields the C1 dependency. The link proves neither call frequency nor shared ownership.

**Component (C3)** — a part of a container's implementation. A graph may expose its domains, actions, entities and adapters. Code is the next level. Deployment describes where a container runs.

**Graph history** — revisions attributable to a container through a resolved repository, branch and file. A separate graph address can point to a live graph with a different version. The [source rules](catalog-filling.md#container-sources) preserve both.

## Story Map reference

**User story map** — in the complete example one map covers a boundary. Product views filter that same map. Story Map supplies stages under Backbone functions and places stories below them.

**Stage** — an ordered step under one function. Story Map owns `StoryMapStageCoreEntity`, its optional personal assignment and its two-way link to stories.

**Release slice** — a horizontal group of stories delivering a goal, such as an MVP. Slices have an order, optional target date and optional owner. A story may be unplanned or assigned to one slice. Its containers can each run different code versions.

**Initiative** — the reason for a group of stories. A PR/FAQ has one immutable author. A story may have one initiative or none. A draft can be approved, then completed. A draft or approved initiative may also be rejected.

**User story** — who wants what and why. It belongs to one stage and retains its identifier on a move. Its system identifies where the need arises. Its ordered plan identifies what needs to change.

**Plan step** — work in one container of this boundary. A portal story may require work on Platform's Authorization. A step at the bank describes a request to the partner. Steps start in `todo` and finish in `done`.

**User story lifecycle** — backlog, elaboration, ready, in progress and done, with revision and rejection paths in the [state table](data-model.md#a-story-and-its-plan). Ready requires a system and at least one step. Done requires all steps complete and acceptance of the story.

**Mob elaboration** — the team works out the story together. An assistant could propose a system and steps from authorized graphs. Only accepted decisions would enter the catalog under the accepting person's name.

## Changes and history

**Two times** — catalog time records changes to objects and links. Code time follows one container's graph versions. A catalog date can suggest a revision. The user chooses whether to open it.

**Catalog editing** — changes to the current view recorded with author and time. Undo creates a new change subject to current permissions and dependencies. A past view stays read-only.

**Deletion** — removal after all applicable checks. A refusal leaves every record and link unchanged.

- Funding, integration responsibility, each selection as a function served and each stage independently protect a function. Reassign required roles, remove optional selections and move or safely delete stages in the consuming plugin. Switching the portal's funder from Sales to Finance still leaves Sales protected while the portal serves it.
- A product must be empty and clear of stories and other incoming protections. Transfer Booking to another product in the same boundary or delete it separately after checking its dependencies. Calling Platform alone does not block removal of the consumer.
- Check both the bank and its entry point. Remove them together only when both are clear. A call to the entry point blocks the pair.
- Move stories before deleting a stage or release slice. Reject stories and initiatives to keep their history. See the [deletion rules](data-model.md#editing-and-deletion).

**Catalog comparison** — a read-only comparison of A and B by stable identifier. A rename, move or transfer counts as one change. Inspect old and new values with the author and time.

## Not yet defined

- Handing over and deleting a boundary, and any finer permissions within it.
- Initiative content and ownership beyond authorship, slice states, step ownership and graph edits from a plan.
- How to classify configured SaaS, describe integrations without AOA, grant repository access and compare declared calls with tracing.
- Deployment views and the representation of C4 people.
