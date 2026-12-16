# Changelog

## 1.0.0 — 2026-12-16 13:12

### Added

The optional `maxitor-extension-events` wheel receives verified events through `events-accept.accept`. It commits one decision per event id in `ext_events.event_submissions`. Retrying a submission returns the original result. A refused record retains its code without the event body. ([#95](https://github.com/bystrovmaxim/gnomon/issues/95))
