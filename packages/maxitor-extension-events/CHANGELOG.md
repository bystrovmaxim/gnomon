# Changelog

## 1.5.0 — 2026-12-20 17:54

### Added

An [optional subscription](README.md#subscribe-to-an-optional-source) receives events written while its permission was active. Reconnecting starts a fresh period. A late arrival from the gap stays out, and a broader permission cannot reveal extra fields from an earlier event.

A confirmed withdrawal closes only the affected deliveries. Other work keeps its queue order. After a lost reply the worker retries the same delivery, so the receiver can return its saved result. Upgrading preserves existing positions and acknowledgements. Use events 1.5.0 with Maxitor 4.26.0 or a compatible later 4.x release. ([#143](https://github.com/bystrovmaxim/gnomon/issues/143))

## 1.4.0 — 2026-12-17 01:55

### Changed

The [organization journal](../../docs/extensions/events/journal.md#identify-an-edit-in-notes) receives every validated field a plugin sends, including events outside ordinary subscriptions. The extension uses a single rule for all plugin sources. Core events keep their metadata alone. Use the [SDK 2.1.0 journal receiver](../../docs/plugins/compatibility.md#moving-an-installation-to-delivery) and Event Log 1.3.0 when upgrading. ([#95](https://github.com/bystrovmaxim/gnomon/issues/95))

## 1.3.0 — 2026-12-16 15:33

### Added

The [delivery diagnostics](../../docs/extensions/events/index.md#diagnose-a-writer) distinguish a blocked subscriber from a writer that cannot submit its events. An administrator can review one organization's queue and stop retries for one failed position. Installation operators can see late reports, pending bytes and the id and reason for a refused event. The extension stores these signals separately from event content. ([#95](https://github.com/bystrovmaxim/gnomon/issues/95))

## 1.2.0 — 2026-12-16 14:47

### Added

The [delivery worker](../../docs/extensions/events/index.md#run-delivery) sends events in order to each subscriber in each organization. If a reply is lost, it retries the same event while other queues continue. An explicit skip records one decision and advances that queue. The worker closes old deliveries when access ends and keeps every day with outstanding work. ([#95](https://github.com/bystrovmaxim/gnomon/issues/95))

## 1.1.0 — 2026-12-16 13:57

### Added

An acceptance now commits every matching subscriber copy and the separately approved organization journal entry together. Each queue keeps its own positions across upgrades. Repeating an id returns the saved decision. An event with no recipients leaves no payload. On upgrade the extension finishes earlier committed records before serving new requests. Review the three socket grants and seven [profile values](../../docs/extensions/events/index.md#approve-the-extension) before activating the new wheel. ([#95](https://github.com/bystrovmaxim/gnomon/issues/95))

## 1.0.0 — 2026-12-16 13:12

### Added

The optional `maxitor-extension-events` wheel receives verified events through `events-accept.accept`. It commits one decision per event id in `ext_events.event_submissions`. Retrying a submission returns the original result. A refused record retains its code without the event body. ([#95](https://github.com/bystrovmaxim/gnomon/issues/95))
