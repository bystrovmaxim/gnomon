# Maxitor events extension

This optional wheel provides durable event intake and ordered delivery for Maxitor 4.23.0. The entry point `maxitor_events:bind` supplies private AOA actions for receipt inspection, atomic routing, delivery and manual resolution. The [plugin guide](../../docs/extensions/events/index.md) shows the recording path, example responses and failure behavior.

## Review the wheel

Run these commands from the repository root in the development environment.

```sh
out=$(mktemp -d)
uv build --wheel --out-dir "$out" packages/maxitor-extension-events
uv build --wheel --package maxitor --out-dir "$out"
maxitor extension check "$out"/maxitor_extension_events-*.whl --core 4.23.0 --core-wheel "$out"/maxitor-4.23.0-*.whl
```

The check reports `maxitor-extension-events id=events version=1.3.0 core=4.23.0`, the SHA-256 of the wheel, seven settings and the requests on three sockets. Compare the result with the [operator profile](../../docs/extensions/events/index.md#approve-the-extension). Review the [passport](src/maxitor_events/maxitor-extension.yaml), [graph](graph.json) and [migrations](src/maxitor_events/migrations/) before approving a profile. The [standard installer](../../docs/extensions/tutorial/index.md) provisions the private role, schema and migration ledger. The core activates the handler only for the approved extension.

## Configure writers

Give each active core process a separate owner-only service key file. The web process uses `MAXITOR_EVENTS_WEB_KEY_FILE` and receives SHA-256 verifiers for the other processes. Give the installer and runner their own key files. Configure `MAXITOR_EVENTS_CORE_URL` for the internal origin if it differs from the default `http://127.0.0.1:8020`. The [operator settings](../../specs/091-plugin-events/contracts/operations.md#operator-settings) list the key names. Plugin backends reuse their own service keys and gateway addresses.

## Start delivery

Follow the [worker instructions](../../docs/extensions/events/index.md#run-delivery) after provisioning the selected extension. Run `maxitor-core worker events` as a separate service. The worker obtains a fresh destination and scoped credential from the active core on each attempt. It leaves a failed position pending and can continue with another queue. The [recovery exercise](../../specs/091-plugin-events/quickstart.md#phase-5-delivery-and-recovery) covers a lost reply, worker restart, duplicate protection and compatible replacement.

## Check delivery health

[Organization administrators](../../docs/extensions/events/index.md#resolve-one-failed-delivery) can inspect and stop further attempts for one blocked event. Only accounts listed in `MAXITOR_EVENTS_OPERATOR_ACCOUNTS` can open the [installation diagnostics](../../docs/extensions/events/index.md#diagnose-a-writer) at `/events`. The worker reports depth, age and retry alarms independently of dispatch. A stale or failed sender has a separate process signal.

## Check the database boundary

Run `python -m pytest -c pyproject.toml -q packages/maxitor-extension-events/tests` with Docker available. The tests build the wheel, load its registered entry point and apply the [schema](schema/events/README.md) in disposable PostgreSQL 16. They cover fresh installation, staged recovery, isolation, key rotation, concurrent retries, approval periods, subscription matching, per-writer limits and rollback when a partition is missing.
