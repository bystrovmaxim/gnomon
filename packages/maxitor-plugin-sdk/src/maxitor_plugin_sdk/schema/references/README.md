# Storage for protected references

Every opted-in plugin release has an isolated schema. The installer reads the reviewed passport and chooses the owner or consumer set, or both. Both roles share one admission record per organization and installation. Owners store public lifetimes, individual protections and the result of each step. No stored link requires a foreign key to a different plugin or database.

## Installation

1. The offline compiler reads each SQLAlchemy Core definition here. Run `python -m maxitor_plugin_sdk.schema.build` in the development environment to regenerate [the installation manifest](../reference-manifest.json). The SDK tests compare it with the snapshot.
2. The installer creates the business tables and any event receipts, then the shared and role-specific reference tables. It adds local keys and indexes, comments and fixed dictionary entries in that order. It rejects a business name that would shadow an SDK object.
3. The installer owns all structures. It verifies the column layout and creates a held admission for the selected installation. Only a verified selection may enter the open state. Applications take a shared admission lock for writes. Maintenance takes the exclusive lock on the same organization and installation.
4. The version login can read the dictionaries and admission. It can append decisions and intervention attempts. It may close a target lifetime or advance a protection state. It has no delete or schema creation privilege on these structures. No caller can supply SQL in a plugin passport.

## Owner data

The owner publishes a local lifetime in `reference_targets` with the business revision. It writes one `protected_references` row per consumer generation. The consumer supplies its installation, source lifetime, slot and operation through a verified request. The owner checks live protections under the target lock before removing any object. `reference_decisions` stores the immutable request fingerprint and result for replay, even for a cancellation received before reservation. `reference_repair_attempts` records the assessed operator request, including refusals.

The fixed admission and protection states and the step, outcome and reason codes come from the corresponding SDK lifecycles and dictionaries. The snapshot preserves prior values. Application code never seeds them.

## Consumer data

A source owns stable slots. Each attempt allocates a new generation in its slot. The partial unique index limits current choices to one per slot. The unconditional key on organization, slot and generation lets the operation refer to a previous choice even after its removal. Both generation references use that key. A replacement must name a different previous generation.

The operation retains the original request fingerprint and local outcome. Its organization code and the attachment’s owner passport ID let a restarted backend look up the current route. It must verify the original organization and both installations before sending evidence. Each step carries its own claim, expiry and acknowledgement. The update grants exclude all identity, routing and input columns. A plugin that uses both roles still has one admission record and one step dictionary.

## Inspection

The compiler also records the ordered PostgreSQL types, primary key and referenced tables for each role. The installer uses `reference_inventory` and `reference_permissions` to check the deployed schema before accepting removal. Shared dictionaries participate in verification and stay outside the organization's cleanup.
