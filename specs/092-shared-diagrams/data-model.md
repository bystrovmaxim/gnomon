# Data model · Shared diagrams

[Plan](plan.md) · [Specification](spec.md)

This is a model of client values, private test data and release artifacts. The viewer keeps its existing server responses and history. No new persisted core entity, table, migration, event stream or graph format is needed.

## Identity and ownership

| Value | Key and required fields | Owner and rules |
| --- | --- | --- |
| Source context | Host-local source key, organization and plugin when applicable, access generation | Host. Use an opaque key in the drawing. Credentials, paths and account records stay outside. Invalidate the entire context on loss of access. |
| Revision | Source key, immutable revision ID | Host. The fixture maps a UTC instant to one authorized snapshot. Two dates can resolve to the same revision. |
| Diagram input | Contract major, family, source, typed scope, ordered revision selection, permitted initial data and reader | Host supplies immutable views. Scope distinguishes a map, domain, system, entity and status field, action or event as appropriate. No implicit source, date or second revision. |
| Comparison | Before and after revision IDs, mode, displayed pane | Host. One has a single revision. Diff combines ordered values while preserving origins. Split renders one pane per side even when the phone shows only one. Never infer the role from date order. |
| Viewer instance | Mount identity, region key, current generation, input, viewport and device scale | One per rendered region. Distinct instances can have identical inputs. Stable region names can cross peers. Local mount tokens cannot. |
| Interaction state | Camera, focused element, hover, selection, filters, layout, grouping, expanded and folded sets, current step | Instance. Initialize from the host's allowed settings. Only explicit host commands coordinate views. |
| Diagram element | Family, scope, element kind and semantic ID within a revision | Drawing. Labels are data. Repeated visual copies carry an occurrence key in addition to the semantic key. |
| Relationship | Stable edge ID or the existing family-specific composite key, endpoints and ports | Drawing. Require valid endpoints in the declared resolution scope. Retain direction, field and occurrence even when endpoints match another relationship. |
| Change | Semantic key, original and current values where permitted, status, side and original traversal index | Existing comparison data. Added has no earlier value, removed has no later value. Unchanged and absent are distinct. Hidden rows never change the underlying order. |
| Pending work | Mount token, input generation, request key, sequence, cancellation and cleanup handle | Instance. Include ordered revisions, scope, access generation and relevant layout parameters. Never key on visible labels, a bare revision or a DOM ID. |
| Shared location | Page, diagram scope, stable region, semantic target and occurrence, current bounds and fractional point | Host transports existing pane, moment and focus context. The receiver resolves the object again using its own authority and geometry. A hidden or forbidden object has no visible location. |
| Library release | Package name, exact version, contract major, manifest, content SHA-256 and evidence | Maintainer. One immutable source and asset set per release. R1 and R2 may both display the same two graph snapshots. |
| Consumer pin | Consumer identity, exact library release and source digest, dependency lock | Each build bundles its own verified library files. A change to one pin affects only that build. |

A source owns many revisions. One input chooses one or two. One or more instances may consume that input without sharing mutable state. A selected element belongs to a particular occurrence and pane. A release can serve many consumers. A consumer build uses exactly one release.

## Identity examples and validation

- `invited_by`, `accepted_user` and `decided_by` are three edges from `InvitationCoreEntity` to `UserCoreEntity`. Use the full native edge key, including the field. An endpoint pair alone would collapse all three.
- Keep map IDs, ERD fields and frame identities, actor/action links, status transitions, and event method and port keys. Preserve source order. Equal captions are valid. Relabeling a retained ID cannot introduce a removal and an addition.
- Validate within each typed set and requested chunk. Previously declared boundary references may resolve through the authorized overview. Reject a duplicate in a set, missing required endpoint, invalid geometry or incompatible response. Never create a placeholder edge to an unknown object.
- Preserve the distinction between missing storage information and a known empty physical group. Preserve absent change kinds as filter rows. Empty results are valid only after a successful read.
- A test snapshot has a source digest, revision ID, UTC point, protocol version and a manifest of authorized logical reads and hashes. A comparison read names both snapshots. A consumer cannot use its release version as a graph revision.

## State transitions

| Trigger | Transition | Guard and effects |
| --- | --- | --- |
| Mount or replace | idle or active → loading | Increment generation before cancelling previous work. Remove previous content, bounds, cards and pending notifications. Validate before painting. |
| Authorized response | loading → ready or empty | Require the live ticket. A zero-sized region waits for real bounds. An empty filter keeps its controls. |
| Detail, layout or progressive read | ready → pending operation → ready, empty or local error | Only the latest matching operation may publish. A detail failure leaves the allowed drawing intact. A failure emits no clear. |
| Hide, resize or show | ready → suspended → ready | Stop hidden work and pointer publication. On reveal measure and reproject before accepting hits. Preserve valid state. |
| Failure or correction | loading or ready → recoverable error → loading | Use a fresh ticket for retry. Input replacement can correct invalid data. Keep the sibling region usable. |
| Access withdrawn | any live state → denied | Immediately remove protected data, locations, caches, in-flight work and shared overlays. Require new authorization for another input. |
| Close | any live state → disposed | Terminal. Unregister and release resources. Drop every late completion. |
| Follow | independent → following → exploring → following or independent | Maxitor owns the state machine, deadline, active tab and latest frame. A remote apply is silent. |
| Library version in A | Build with R1 → rebuild with R2 → rebuild with R1 | Verify the loaded release and the same drawings on both revisions. Reuse the unchanged B build throughout. |

See the [drawing](contracts/viewer.md), [panel](contracts/panel.md), [fixture](contracts/fixtures.md) and [release](contracts/delivery.md) contracts for the boundaries.
