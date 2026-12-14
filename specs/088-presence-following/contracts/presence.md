# Core presence transport

The outer frame implements the roster, Follow and Stop. Later phases add motion and leadership hand-over. The public address is a same-origin WebSocket at `/api/v1/organizations/{code}/presence`. Use the session cookie, exact public Origin, an active organization membership and the [tab binding contract](access.md). Only the outer frame owns the socket; plugin and administration panels use the existing frame bridge. No client frame chooses an account, role, group or delivery recipient. The person selected as a Follow target is an opaque identity learned from an authorized roster.

## Integration

Register the WebSocket on the core's AOA adapter alongside its HTTP actions in `packages/maxitor/maxitor-core/maxitor/core/server.py`. Declare resources explicitly. The adapter dispatches open, close and control messages to actions. High-frequency frames enter a validated relay bound to an admitted channel. Core actions own follow, authorization, cooldown and admission decisions. The resource holds live connections, indices, timers and delivery buffers. The read-only guard must consult the same authority as follow transitions.

The pinned adapter accepts a connection, calls its coordinator once and then dispatches messages. The core coordinator returns a guest context for missing credentials. The open action must require an authenticated account, validate current rights and reject an untrusted Origin before allocating a slot or releasing any snapshot. Close or freshly authenticate by session expiry. Sign-out, role changes, plugin disablement and record access changes must invalidate live grants. Relay frames bypass the adapter's action-parameter validation; validate their complete envelope before use.

The viewer already declares an AOA socket at `/api/v1/rooms/{room_id}/live`. Reuse the adapter capability, source throttles and useful graph algorithms. Its room id, anonymous participants, cap of 20, two-minute timeout, room-wide broadcast and viewport-based pointer selection do not form the new protocol. The local stand starts Next and the core on distinct ports. Verify the real Upgrade and cookie through the public origin in both development and the deployed frontend. Route this path to the core at the front proxy if the existing HTTP fallback rewrite cannot forward upgrades. Verify that installing the `core` extra alone installs a working WebSocket backend.

The initial deployment has one authoritative core process for this live state and the tab write checks. The CLI already starts one Uvicorn process. Multiple independent in-memory registries would partition the roster and write decisions. A deployment with multiple processes must route **all** collaboration operations and tab-context lookups for an organization to the same owner or supply a shared authority before enabling this feature there. Measure the single-process limit separately from group workloads.

## Phase 2 wire protocol (version 1)

1. Issue a binding with the [HTTP action](access.md). Upgrade the public socket with the session cookie and Origin, without query parameters. The admitted socket receives `{"type":"ready","version":1}`. Send `{"type":"attach","version":1,"binding":"<binding>"}` within eight seconds and wait for `attached`.
2. Send `{"type":"view","page":"/core/settings/users","view":1,"active":false}`. Use `/` for the organization root and prefix other paths with the owner. Increase the view number on navigation. Explicit user activity sets `active` for that report. A reconnect reuses the binding and obtains a fresh snapshot.
3. A snapshot or delta carries the version, echoed view number, page revision, zero-based chunk index, completion flag, public people rows and removed ids. Apply a revision only after its last chunk. A `more` flag or a coalesced `roster_changed` hint asks the client to repeat its current view request. Each delivery rechecks the recipient's current grant. Large rosters are read in bounded batches. A periodic read also refreshes permissions on a quiet page.
4. The adapter closes a full connection with `4429` before any roster data. An invalid binding yields `4409`, a replaced generation `4410`, and a changed grant `4411`. On expiry the client obtains a fresh binding if its cookie has been renewed. Counts reflect direct followers.

## Phase 3 follow messages

A compatible core adds `"follow":1` to `attached`. The frame can then include `collaboration:true` and the query string in a view. It sends `follow` with an opaque target from the current roster, a request ID and the observed topology revision. A null target requests Stop. `follow_result` acknowledges the operation. The next `follow_state` reports the current mode revision, leader, access decision and authorized destination. A blocked destination contains only the recipient's last readable address or the organization root. The shell applies history and comparison through its ordinary address handling.

## Messages

Proposed type names below describe the contract. Message bodies are JSON objects with a required `type`. Negotiate a protocol version before activating follow controls. Separate the organization/page roster from private group state and restrict changes to the applicable audience.

| Direction and family | Payload and response |
| --- | --- |
| Tab → core: attach, activity, page | Bind the channel through a server-issued tab context. Report visible user activity and a canonical panel address. The core validates its path and scope and chooses the person's active tab. A private address and filters are never broadcast in the page roster. |
| Core → tab: snapshot, roster delta | Versioned page roster contains only permitted public identities, display details, follower counts and reconnect status. Send the initial state in ordered chunks with a revision and completion marker; publish later changes as deltas. An independent tab receives no private group snapshot or motion, including when the person follows from another tab. |
| Tab → core: follow, stop, take_lead | Send request id, observed topology revision and target only where required. Apply one serialized transition, reply with its result, new revision and canonical tab mode. Repeating a request after a lost acknowledgment returns the same outcome or a current snapshot; neither a repeated hand-over nor stale Stop may change a newer link. |
| Core → members: group change, navigation | After a transition deliver a private group snapshot or delta, including the root, the viewer's mode and which overlays to clear. A follower receives the root's authorized panel address and shared view, including filters, mode and moments. Keep followers' independent camera movement local. Announce a hand-over or expiry. Leave unrelated participants' panels untouched. |
| Active participating tab → core: pointer | Send page revision, monotonic sample number, side or pane identity, a stable anchor and finite coordinates relative to it. Enforce field, rate and size bounds. The core supplies sender identity, discards stale page samples and sends only to authorized recipient tabs of the same group on that page. For a follower, only the tab that owns the outgoing follow link can send or receive group pointers. Focusing another tab updates roster presence only. For a group's root, the most recently used tab supplies the leader's view and pointer; switching tabs moves that participation to the new tab. Validate the sender and recipient bindings at delivery; retire invalidated bindings and their queued samples on transfer, split or access loss. |
| Root → followers: viewport, shared card | Send the existing canvas state or a card/tooltip anchor. Only authorized group followers receive it. A detached follower retains its frame and still receives permitted navigation. On return request the current frame rather than replaying motion. Resolve content under the viewer's current rights. Local card visibility stays independent. |

Example: on a visible roster Boris picks Anna. His tab sends `{"type":"follow","request_id":"17","revision":8,"target":"anna"}`. The core binds this edge to Boris's tab and replies `{"type":"followed","request_id":"17","revision":9,"leader":"anna","read_only":true}`. Another tab belonging to Boris can still edit if authorized. Boris follows Anna in tab F. He focuses his independent tab I on the same page and moves the pointer over a readable anchor. The header still shows Boris once. Anna receives zero pointer samples from I, and I receives zero peer pointers. Refocusing F and moving there restores ordinary group pointer delivery without a new Follow. If A and B follow C and D follows nobody, D still sees all four in the header on that same accessible page. No pointer frame from A, B or C reaches D's socket.

## Ordering, privacy and flow control

1. Attach snapshots, commands, replies, invalidation and mode transitions are reliable and ordered per connection. Apply them atomically on the client. Reject an obsolete revision with an authoritative resync. Bind freshness to the relevant organization, connection, page and group rather than subtracting counters from unrelated scopes.
2. The server filters **before** transmitting any page address, anchor identifier or coordinates. The receiving user's current page and record grant comes from trusted core/plugin authorization as described in [access](access.md). A browser's claim that an anchor exists is insufficient. Unknown or expired grants suppress the event. Invalidate subscriptions on rights changes, including the history and A/B cases. Do not include card text, form values or record labels in a relay.
3. Use bounded batches of latest eligible positions, with fair rotation for busy senders. Coalesce stale samples while preserving every group's member eligibility. The old route accepts 80 incoming frames/second and the pinned adapter defaults to 4,096 incoming bytes/frame. Keep these bounds and the existing 20/s source pointer throttle. Validate control message size too. Age stationary samples at ten seconds based on their last movement, not their delivery time. A/B coordinates land in the matching pane; anchors that are absent or off-screen do not move the recipient's camera.
4. Bound ordered queues and limit pending volatile batches per connection. The pinned socket channel replaces volatile events by key and has no public purge operation. On a topology/access transition, invalidate outstanding batch revisions, replace any buffered private snapshot with an authorized latest snapshot (empty when appropriate), and recheck membership and grants at dispatch. If the transport already owns an unsent private payload that cannot be replaced safely, close that affected channel and reconnect it against a fresh snapshot. Test a paused writer during a group split. An already transmitted frame from an older revision cannot restore an overlay after a clear.
5. Distinguish invalid credentials or revoked access from temporary admission failure. Give the shell a stable saturation result for a capacity refusal, before roster/group data. Keep authorized ordinary HTTP use available. Retry the live connection with capped backoff and jitter; recover without reloading the page. An existing follower's transport failure or an absent client mode must never authorize a write.

## Validation boundaries

Test the origin and session through the actual stand, two channels with a failover generation, duplicate commands, a stale sample crossing a split, and three authorized people sharing a page while only two follow. Include record access revoked during a pending batch and a card in a historical comparison. Verify at the receiving socket as well as on screen. For scale tests, record browser frame times and movement-to-display latency while clients are actually consuming updates; a successful enqueue count alone cannot establish delivery.

## Phase 4 camera transport

The selected leader tab receives `share_camera: true` in its follow state. It coalesces observations for 80 ms and sends the latest `cameras` in a view update. The map supports the keys `one`, `a` and `b`. The core delivers frames when the follower is on the authorized destination with the matching query. A blocked viewer receives an empty map. Detaching and returning are local choices, so the core can continue sending the latest permitted frames.

## Phase 5 shared cards

The participating leader publishes a `cards` map on the existing view message. Each entry addresses one pane and contains a bounded anchor and a kind. Each follower receives a fresh map of permitted identities in `follow_state`. Missing entries close old overlays. For administration, check the section and record in the corresponding snapshot under current administrator access. For a plugin, ask the installed backend’s `follow-anchor` read for each identity with the sender’s and then the viewer’s separately scoped token. Missing support, timeouts and negative reads suppress the identity. Before sending, recheck the receiving channel, view request, follow revision, root and source state.

## Leadership hand-over on the wire

The attachment advertises `take_lead: 1`. The follower sends `{"type":"take_lead","request_id":"handover-1","revision":1}`. The socket binding identifies the candidate. A successful `follow_result` acknowledges revision 2. A subsequent authorized `follow_state` supplies the current mode, remaining `cooldown_ms` and whether the leader's current page supports draft recovery. The previous leader's owning tab also receives the hand-over revision and name. Repeated views of that revision reuse the same notice.

### Pointer frames on the version 1 socket

A pointer-capable tab requests `pointers: true` on its authorized `view`. A participating tab receives `pointer_epoch` in `follow_state`. The epoch identifies that tab's current group and view. On a live organization record a sample can read:

```json
{"type":"pointer","epoch":8,"view":2,"seq":17,"point":{"pane":"one","anchor":"organization:acme","x":0.25,"y":0.75}}
```

Each eligible recipient gets a `pointers` batch carrying its own epoch and view. A row identifies the person, sample number, pane, anchor, normalized coordinates and remaining lifetime in milliseconds. The attach and batch frames include a monotonic server clock so the client can subtract time spent in transit. A null point clears a former position. `pointer_reset` supersedes the entire queued batch for its epoch. The client clears all overlays immediately and waits for a fresh grant.
