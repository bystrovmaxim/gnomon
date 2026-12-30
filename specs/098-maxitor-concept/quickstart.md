# Verify the Maxitor concept

[Plan](plan.md) · [Acceptance scenarios](spec.md#user-scenarios--testing) · [Graph contract](contracts/concept-graph.md)

Work from the repository root in a disposable checkout. The concept uses Python 3.12 or later, the pinned AOA submodule and the existing viewer. Only the browser walkthrough needs Node.js and npm. No PostgreSQL database, organization, plugin installation, server deployment or repository credentials are needed to inspect this model.

## Check the starting point

In a fresh checkout, prepare the dependencies once.

```bash
git submodule update --init --recursive
uv sync --frozen --all-extras --all-packages
```

This read-only check works before and after the change.

```bash
uv run --extra dev graph-builder validate specs/059-maxitor-concept/model/graph.json
```

At `fe0b05ed` the result is `ok 2.0: 141 nodes, 236 edges`. The current 17 entities split across Organization, Backbone, Landscape and Story Map as 3, 1, 6 and 7. Use the [ownership table](data-model.md#ownership) and named relationships to evaluate the revision. Counts alone cannot detect a missing role or a switched owner.

## Verify the implementation by phase

Run only the matching line at the end of each implementation phase. The first three selections use a fresh subprocess export before writing the tracked graph. The projection selection also compares against the saved bytes.

In the membership selection, test the actual `BusinessAreaCoreEntity.position` field in an isolated model process. Use its declared validation metadata, for example with `TypeAdapter(BusinessAreaCoreEntity.model_fields["position"].rebuild_annotation())`. Check that `-1` raises a validation error and `0` and `1` pass. Remove the minimum in a disposable copy to prove this check fails. Protocol 2.0 exposes the integer type without the minimum.

```bash
uv run --extra dev pytest -q tests/scripts/test_maxitor_concept.py -k vocabulary
uv run --extra dev pytest -q tests/scripts/test_maxitor_concept.py -k membership
uv run --extra dev pytest -q tests/scripts/test_maxitor_concept.py -k landscape
uv run --extra dev pytest -q tests/scripts/test_maxitor_concept.py -k projection
```

For each new test, first break the behavior it protects in isolation, confirm the expected failure and restore the change. For example, drop the served-functions edge from the projection input while keeping the funding edge. The two-role assertion must catch it. Use a separate example for two owners. Never edit the checked-in graph by hand.

After the phase tests pass, finish every graph-changing phase with the standard writer and inspect the changed paths.

```bash
./update-graphs.sh
git diff --name-only -- ':(glob)**/graph.json'
```

Only `specs/059-maxitor-concept/model/graph.json` should change for this work. Review the initial formatting and identifier changes separately from changed fields. Include the graph with its model changes. CI checks the registered export against the saved file on the pull request.

## Review the examples

Use the [worked example](data-model.md#worked-example) and a second boundary with the same function names. The numbers after each story refer to its acceptance scenarios. Assert the shape of the exported graph mechanically. For record-level constraints, review positive and negative examples against the written rules. An example of a rejected assignment describes future catalog behavior. It makes no claim that a running plugin enforces it today.

| Story and criteria | Exercise | Expected result |
| --- | --- | --- |
| US1 (1–4) · SC-001 | Block one of two memberships of one account. Trace two client boundaries without plugins. Compare an open boundary, a closed one and recovery without an active owner. | Only that membership is blocked. No inherited grant. The proposed administrator recovery power alone gives no entry. Readers can classify each case as shipped or planned. |
| US2 (1, 6) · SC-002 | Check positions −1, 0 and 1. Assign Ivan to Finance, revoke and restore his access, replace him and clear the assignment. | Only −1 is invalid. Revocation immediately denies access while preserving the person and history. A vacancy is distinct. The function's order, funding of Payments and responsibility for the bank stay fixed. |
| US2 (2, 11) · SC-002 | For both system kinds try zero, two and cross-boundary owners for a container. Repeat for the responsible function of each system. Try removing the bank separately and with its entry point. | All invalid examples fail. One matching owner and one responsible function pass. Products can have zero containers. A bank with zero or two entry points fails. Delete the pair only when both are clear. |
| US2 (10) · SC-005 | Start with the empty portal alone, funded by Sales. Select Sales and Customer Support. Try deleting Sales, switch funding to Finance and try again. Clear the selected set. | The portal appears under both selected functions before and after the funding change. The selection alone still protects Sales. Clearing the set leaves the portal ungrouped. Check each [remaining use](data-model.md#business-function-deletion) separately. |
| US2 (9) · SC-002, SC-005 | Trace Booking and Payment service to platform Authorization. Follow the payment call to the bank. Try [deleting the portal](data-model.md#software-system-deletion) before and after transferring Booking to Payments. | The portal must be empty and clear of incoming blockers before deletion. Transferring its last container preserves the portal's business links. Booking and Payment service still use the same Authorization container. |
| US2 (3, 5) · SC-002, SC-003 | Exercise all eight subsets of repository, graph and service for each container kind. Apply the [mapping](data-model.md#container-sources) to all three old fields. | All 16 combinations preserve identity. Reject credentials. Record an ambiguous destination as unresolved. A documentation address cannot establish a running service. |
| US2 (4, 7) · SC-003 | On both GitHub and GitLab compare two files on one branch, then omit the branch or file. Compare repository 2.0 with live 1.8. Remove each source separately. | Only a resolved project, branch and path establish repository history. Each version retains its source. Removing one preserves the other. |
| US2 (8) · SC-003 | Give two containers the same project, branch and file. From that starting point, [remove or replace](data-model.md#repository-changes) the first container's repository link. Try replacement with no details, only a branch, only a path and both. | No old branch or path carries over. Only explicitly supplied details remain. Earlier revisions, graph and service links and the other container's binding and history survive. |
| US3 (1–4) · SC-004, SC-005 | Check ownership in the ERD walkthrough below. Follow a map from two product views, then follow a stage, a story and a plan step. Compare the graphic and the text. | Each entity has one domain and one matching resource. One map per boundary in the complete example. One stage type in Story Map. The stage and story link both ways. The step points to a Landscape container. A contradictory example blocks acceptance. |

## Inspect the saved graph in Maxitor

Start these processes in separate terminals from the root of the same checkout. Use free loopback ports. Restart the local viewer API if it already holds an earlier snapshot at the same address.

```bash
python3 -m http.server 8899 --bind 127.0.0.1 --directory specs/059-maxitor-concept/model
```

```bash
uv run --extra dev uvicorn maxitor.web.api.app:app --host 127.0.0.1 --port 8000
```

```bash
cd packages/maxitor/maxitor-web/client
npm ci
npm run build
npm run preview -- --host 127.0.0.1 --port 5173 --strictPort
```

Use the built preview so the browser receives the bundled ERD layout worker. Open the [all-domain ERD](http://127.0.0.1:5173/?source=http%3A%2F%2F127.0.0.1%3A8899%2Fgraph.json&view=domain-erd).

1. Compare **Logical** and **Physical**. Expect four domains and four storage groups. Inspect each entity's resource, including both dictionaries and both software system variants.
2. Follow Container → Software system → Business area. Check both named roles and their declared direction. In Landscape, enable one-hop neighbors to include Backbone. A one-way link has an inferred reverse marker. Use the descriptions and example records to confirm that several systems may serve one function.
3. Inspect the Boundary descriptions for the difference between current membership and proposed grants. Trace the stage, story and plan step. Check each published domain link against its actual exported ID.
4. Record the revision, graph version, observed groups and any discrepancies. Stop only the processes started for this walkthrough. The regular browser suite runs separately on the clean pushed commit alongside CI, once a pull request is authorized.
