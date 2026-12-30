# How to fill the Maxitor catalog

This is a worked example for the [concept model](data-model.md). Follow it on paper or inspect the corresponding types in the [ERD](data-model.md#how-to-build-and-view-the-graph). The [planned plugins](epics.md#delivery-order) will provide the editors and import actions.

## Start with the business

Create Sales, Customer Support, IT and Finance in that order in one boundary. Backbone stores an integer position for each function. Positions 0 and 1 are valid, −1 is invalid. Give Finance to Ivan. He can lose access without losing the assignment. Authorized readers see his name and the access problem until access returns or they replace or clear the assignment. A vacancy has no person. None of these changes moves Finance or changes which systems it supports.

In Landscape, record one responsible function for each system. It funds a product or manages an external integration. Select the functions served independently. Start with the empty portal, select Sales and Customer Support, then complete the other rows.

| System | Responsible function | Functions served | Owned containers after setup |
| --- | --- | --- | --- |
| Customer portal | Sales | Sales, Customer Support | Booking |
| Platform | IT | IT | Authorization |
| Payments | Finance | Sales, Finance | Payment service |
| Bank (external) | Finance | Sales, Finance | Bank entry point |

**Check grouping before adding Booking.** The empty portal appears under Sales and Customer Support, in Backbone order, with no stories. Change the funding to Finance. The two groups remain. Clear both selections and the portal becomes ungrouped. Restore the original values for the rest of the example.

**Trace ownership.** Booking and Payment service consume the same login interface. Its publisher is Authorization and its only owning system is Platform. Payment service also uses the bank's payment interface. Follow its publisher to the bank entry point, then the bank and Finance. These calls determine the system dependencies. They never assign a business function to a container or change the consumers' business relationships.

### Try invalid entries

Repeat each test with another boundary that also has Sales and Finance.

| Try | Decision |
| --- | --- |
| Give the portal or bank zero or two responsible functions, or use the second boundary's Finance | Reject. Require one local function even when the selection of functions served is empty. |
| Select the other Sales as a function served | Reject. Match identifiers and boundary membership, even when names agree. |
| Give Booking or the bank entry zero or two owning systems, or an owner from the other boundary | Reject. Each must have exactly one system in its own boundary. A personal assignment cannot replace it. |
| Leave a product empty | Allow. The product keeps its funding and selections. |
| Create a bank with zero or two entries, move its entry or remove either alone | Reject. The bank and its one entry have a common lifetime. |

### Resolve each dependency

- In the portal-only example Sales has two protections. Switching the funder to Finance releases one. Explicitly deselecting Sales releases the second. In the full catalog, check Payments and the bank as well. A stage is another independent protection. Follow the [four release procedures](data-model.md#business-function-deletion).
- Booking blocks deleting the portal even with no stories. Transfer Booking to Payments in the same boundary. Booking keeps its identity, history and use of Authorization. The empty portal and both products' business roles remain. Remove the portal only after resolving incoming stories and other protections.
- Payment service's call prevents removing the bank and its entry. Resolve the call and any other dependencies on either record. Delete the two together. A failed check leaves both intact.

## Container sources

Choose each destination separately. The same eight choices for Booking and for the bank entry give **16 valid combinations**. A dash means no link.

| Repository | Separate graph | Running service | Internal container | External entry |
| --- | --- | --- | --- | --- |
| — | — | — | Valid | Valid |
| Yes | — | — | Valid | Valid |
| — | Yes | — | Valid | Valid |
| — | — | Yes | Valid | Valid |
| Yes | Yes | — | Valid | Valid |
| Yes | — | Yes | Valid | Valid |
| — | Yes | Yes | Valid | Valid |
| Yes | Yes | Yes | Valid | Valid |

- `repository_url` identifies a GitHub or GitLab project. `repository_branch` and `repository_graph_path` are optional details of this binding. The file is relative to the project. Without a project leave both details unset.
- `graph_url` identifies a graph file or a live graph endpoint independently of the repository.
- `service_url` opens the running service. A catalog reader must never assume it serves graph data.

Reject embedded credentials, including tokens in query strings or fragment keys. Authenticate through approved provider access separately. Preserve the container identifier and relationships on every edit.

### Repository history

Use these illustrative project paths with the same two containers. They require no network calls.

| Provider | Project and branch | Booking file | Payment service file |
| --- | --- | --- | --- |
| GitHub | `example/shop` on `main` | `booking/graph.json` | `backend/graph.json` |
| GitLab | `example/team/shop` on `main` | `booking/graph.json` | `backend/graph.json` |

On each provider, start with different files. The fully resolved instance, project, branch and path identify each history source. Omit the branch or file and repository history for that container is unresolved. Keep its known details. Its independently supplied live graph and service can still be opened.

Now select `backend/graph.json` for both on the same branch. The two records share a source and keep distinct identities, relationships and binding histories. A committed graph can be at **2.0** while the live endpoint still reports **1.8**. Display each version with its source. Removing either leaves the other intact. Clearing the service link changes neither graph.

### Repository changes

Start each row from the shared GitHub source above. Change only Payment service. On replacement clear both old details first and apply only the values explicitly supplied with the new GitLab project. Repeat in the reverse direction. Never reuse a branch or path merely because the same name exists.

| Edit | Current project | Current branch | Current file | Repository history |
| --- | --- | --- | --- | --- |
| Remove | — | — | — | No current source |
| Replace without details | `example/team/shop` | — | — | Unresolved |
| Supply branch only | `example/team/shop` | `release` | — | Unresolved |
| Supply file only | `example/team/shop` | — | `service/graph.json` | Unresolved |
| Supply both | `example/team/shop` | `release` | `service/graph.json` | Available once resolved |

Each row preserves earlier revisions, the separate graph and running service, and Booking's entire binding and history. Changing only a graph or service address leaves every repository detail intact.

### Reading earlier examples

| Earlier name | What to keep | What to flag |
| --- | --- | --- |
| `graph_history_url` | Set `repository_url` to the verified project. Keep only the branch and file that can be identified unambiguously. | An ambiguous branch or file leaves history unresolved. A project page alone supplies neither. |
| `live_graph_url` | Use `graph_url` for a confirmed graph file or endpoint. If the address is known only to open a service, consider it only for `service_url`. | Leave an unknown target unset. Never replace a different verified address silently. |
| `service_url` | Retain a confirmed running service address. | A documentation page or API guide supplies no running service. Leave it unset and flag it for review. |

Keep both graph sources when present. Flag conflicts and unsupported values for review without storing secrets, guessing missing details or fetching addresses. This mapping changes no production data.

## What code can supply

People select systems, business roles, ownership and destinations. Code can describe an adapter's interface and protocol, the actions it exposes and a resource's target. A future Landscape import can associate this evidence with its graph revision. Internal interfaces are read-only and can start empty. A partner's interfaces and outbound calls such as webhooks can be entered manually.

Derive C1 links from a consumer and its publisher. Mark unresolved targets for review. A declaration gives no traffic count. Checking calls against traces, identifying endpoints in other frameworks and documenting infrastructure without its own graph remain separate design questions.
