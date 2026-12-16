# Maxitor events extension

This optional wheel provides durable event intake for Maxitor 4.23.0. The entry point `maxitor_events:bind` supplies a private AOA action through the approved `events-accept` socket. The [plugin guide](../../docs/extensions/events/index.md) shows the recording path, example responses and failure behavior.

## Review the wheel

Run these commands from the repository root in the development environment.

```sh
out=$(mktemp -d)
uv build --wheel --out-dir "$out" packages/maxitor-extension-events
uv build --wheel --package maxitor --out-dir "$out"
maxitor extension check "$out"/maxitor_extension_events-*.whl --core 4.23.0 --core-wheel "$out"/maxitor-4.23.0-*.whl
```

The check reports `maxitor-extension-events id=events version=1.0.0 core=4.23.0`, the SHA-256 of the wheel and the single request `events-accept.accept`. Review the [passport](src/maxitor_events/maxitor-extension.yaml), [graph](graph.json) and [migration](src/maxitor_events/migrations/0001_event_submissions.sql) before approving a profile. The [standard installer](../../docs/extensions/tutorial/index.md) provisions the private role, schema and migration ledger. The core activates the handler only for the approved extension.

## Configure writers

Give each active core process a separate owner-only service key file. The web process uses `MAXITOR_EVENTS_WEB_KEY_FILE` and receives SHA-256 verifiers for the other processes. Give the installer and runner their own key files. Configure `MAXITOR_EVENTS_CORE_URL` for the internal origin if it differs from the default `http://127.0.0.1:8020`. The [operator settings](../../specs/091-plugin-events/contracts/operations.md#operator-settings) list the key names. Plugin backends reuse their own service keys and gateway addresses.

## Check the database boundary

Run `python -m pytest -c pyproject.toml -q packages/maxitor-extension-events/tests` with Docker available. The tests build the wheel, load its registered entry point and apply the [schema](schema/events/README.md) in disposable PostgreSQL 16. They verify restart, concurrent submission, failed commits, writer isolation and ordinary role permissions.
