# Specification quality checklist — presence and following

- [x] Scope, actors, dependencies and the room behavior being replaced are identified.
- [x] Independent and shared viewing have distinct, observable acceptance cases.
- [x] Access revocation, historical reads and preservation of ordinary page behavior have acceptance cases.
- [x] Prototype evidence is distinguished from verification with real participants.
- [x] The roster uses the last-used tab; a follower's independent tab sends and receives zero group pointers even on the same page.
- [x] Leader navigation while a follower is editing has an agreed outcome.
- [x] Reconnect timing and the final end of following are testable.
- [x] Pointer delivery and visibility are scoped to direct and indirect group members, including after a split. Independent participants retain header presence only.
- [x] Group admission, both pointer workloads and the separate per-process capacity measurement are specified.
- [x] The user-visible behavior at process saturation is agreed.

Review against issue #76 on 2026-12-12. All ten requirements checks pass. Prototype acceptance and load measurements are separate delivery steps. The follow-up analysis has settled the load criteria; the standalone ERD regression belongs to #76 and the installed-plugin ERD acceptance belongs to #77 phase 5.
