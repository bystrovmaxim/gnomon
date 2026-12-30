# Gnomon graph viewer changes

## 1.0.9 — 2026-12-30 15:54

### Fixed

The dot field moves and scales with the drawing in all five views. Each drawing keeps its own position when two views share a page. An isolated preview can keep the card field setting in memory without changing the reader's saved preference.

## 1.0.7 — 2026-12-18 02:04

### Added

Draw a graph map, entity relationships, use cases, a lifecycle or events with `Diagram` and a typed reader. Use `DiagramPanel` in a Maxitor plugin to connect the drawing to Now, the camera, Follow and the page controls. Each region has its own selection, reads and cleanup.

The [guide](docs/setup.md) includes working examples, the [drawing contract](docs/api.md) and [how to add another diagram family](docs/adding-a-diagram.md).
