# Presence and following verification

## Phase 7, 12 December 2026

Local worktree on `feature/issue-76-presence-following`, based on `f4f5dfd6`. The main demo uses Notes 0.16.0. The installed Notes comparison ran on 0.17.0 in the isolated QA organization on port 3076.

### Privacy and browser behavior

The adapter tests open seven authenticated sockets. Before the split each of A–D receives the other three pointers, E and F receive each other, and G receives zero positions. When B stops following C, A/B and C/D receive positions only within their new pairs. The second tab of a follower receives zero positions even on the same authorized page. Sending movement there leaves the leader’s socket empty. Switching the root’s active tab retires its old subscription.

A paused writer replaces the old group batch with a reset. Revoking access to a historical administration record removes the grant. A pending record read that finishes after a split cannot deliver its sample. A repeated coordinate cannot extend its ten-second lifetime. An oversized frame closes with 4413. The isolated mutation that renewed a stationary sample failed only the idle-deadline test. Restoring the production rule passed all eleven relay tests.

Two Chrome sessions verified within-record positions in administration and in both panes of Notes Published and Users, including a 390 px follower. Desktop Organization used different zoom levels for the sender and recipient. The standalone ERD on the reference graph responded to pan, zoom and a tap that opened the UserEventChangeProfileSpecEntity card. The installed graph plugin remains part of #77. After the Docker Desktop restart, Chrome opened Ledger and Payments through the main stand’s Notes tree and showed the zoom controls on both pages. The gateway served both the draft and the published view of each item. Two signed-in sessions repeated the phone A/B pointer check on the rebuilt QA stand. T032 requires a repeat on the eventual pushed implementation.

### Capacity

One Uvicorn core worker, a production Next frontend, PostgreSQL 16 in Docker, real WebSockets through the public origin, one Chromium observer and a separate Node load generator process on the same Apple M3 Max with 36 GiB RAM. This workload moves over the live organization record. Plugin-specific access reads have different costs.

The first runs used installed Google Chrome. Each measurement followed 30 seconds of warm-up and lasted 120 seconds. Both failed the 33 ms p95 frame target on this host. Empty-page Google Chrome measured 33.4 ms p95 as well. The Playwright headless Chromium observer measured 16.7 ms on an empty page.

| Connections / movers | Movement to visible position p95 | Frame interval p95 | Unexpected disconnects | Core CPU p95 | Peak core RSS | Received payload | Peak pending senders / per-socket queue |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 100 / 100 | 90 ms | 33.4 ms | 0 | 61.0% | 104.2 MiB | 3.30 GB | 100 / 1 |
| 1,000 / 10 | 124 ms | 33.4 ms | 0 | 44.7% | 151.8 MiB | 2.03 GB | 10 / 1 |

For 100 people the clients offered 236,780 movements. The observer painted 185,697 distinct peer samples. At 1,000 people they offered 22,530 and painted 11,200. Receive bytes include all WebSocket application payloads across the consumers. Core CPU uses one logical CPU as 100%. These two runs preceded the sustained-load and admission checks.

#### Headless Chromium and sustained admission

The repeat used Playwright Chromium 156.0.8078.4 on the same host and loopback network. Before admission, 30 idle readings gave median core CPU of 0.25%, an empty outgoing queue and peak RSS of 163.4 MiB. A movement on the organization anchor uses 138 bytes of JSON for a four-digit epoch, a millisecond timestamp and coordinates of 0.25 and 0.32. The generator and browser share the host clock.

| Connections / movers | Window | Movement to visible position p95 | Frame interval p95 | Unexpected disconnects | Core CPU p95 | Peak core RSS | Received payload |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 100 / 100 | 2 min | 90 ms | 16.7 ms | 0 | 50.9% | 223.5 MiB | 3.13 GB |
| 1,000 / 10 | 2 min | 89 ms | 16.7 ms | 0 | 46.4% | 216.6 MiB | 2.60 GB |
| 1,000 / 10 | 10 min | 87 ms | 16.8 ms | 0 | 48.4% | 153.4 MiB | 12.79 GB |

In the 100-tab run the clients offered 240,326 movements, including 2,330 from the browser. The core counted 238,129 inside its sampling boundaries and coalesced 61,800 pending samples. The browser painted 175,793 distinct positions from all 99 other people. During both minutes the median total outbound queue was zero and the per-socket peak was one. The independent QA stand restarted during the beginning of this run on the same host.

The two-minute 1,000-tab run offered 24,020 movements. The core counted 23,950 inside its sampling boundaries, coalesced 9,890 pending samples and the observer painted 14,090 distinct positions. In the separate ten-minute window the corresponding counts were 120,030, 119,750, 50,500 and 69,390. All 999 simulated tabs received batches, and the observer saw all ten moving peers.

The ten-minute window retained 1,000 connected tabs in all 596 telemetry readings. Each minute had at most ten senders with a pending position. The median number of queued outbound events was zero in every minute. Across all sockets the minute-by-minute peaks were 2, 1,000, 1,000, 1,000, 1,000, 0, 0, 7, 0 and 0. Even at the highest peaks each socket held at most one event.

With the process admission limit set to 1,000, tab 1,001 showed the temporary-unavailability notice. Zoom and opening the organization editor worked while an existing follower continued receiving positions. Closing one admitted connection let the waiting tab join and display the roster without a reload. This establishes 1,000 concurrent connections under the stated mix on this machine. The configured admission limit stopped the next connection. Higher counts and 1,000 simultaneous movers were outside this measurement.
