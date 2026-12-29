# Changelog

## 1.1.0 — 2026-12-29 18:01

### Changed

The observer records deliveries only for the installation that received them. Its saved counter survives removal of a writer. Removing the observer closes pending positions, and a late delivery cannot increment the replacement's counter. Test with Maxitor 4.28, SDK 2.5 and Notes 0.23 or later in the supported range.

## 1.0.0 — 2026-12-20 19:36

### Added

The private observer counts each accepted event once. On the test stand it can run before a compatible source is installed and show the count after a restart.
