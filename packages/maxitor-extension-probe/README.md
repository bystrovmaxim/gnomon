# Probe

This example runs only on the [isolated extension stand](../../specs/090-core-extensions/quickstart.md#prepare-an-isolated-stand).
Only the test core provides its private `probe-read` socket.

On each start, [`bind`](src/maxitor_probe/__init__.py) reads the running version and records one
[observation](schema/probe/README.md) in `ext_probe`. Version 1.1 adds a label to new observations.
The secret stays out of the table and the [graph](graph.json).

The stand builds the earlier release, compatibility wheels and extra permission case in temporary directories.
See the [observed results](../../specs/090-core-extensions/phase-6.md) for the upgrade and recovery checks.
