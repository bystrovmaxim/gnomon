# Setup, activation and recovery

[File formats](files.md) · [Records and lifecycle](../data-model.md) · [Plugin decisions](compatibility.md)

## Publication boundary

`maxitor setup --profile <file>` uses the server's installer credentials. The installer DSN stays in the installer process that coordinates setup. Keep it out of the settings operation and the serving core. Use a trusted deployment parent on a local POSIX filesystem. The operator and the core user can be different accounts. Only the core user can read the resulting settings. Every process performing plugin admission must see the same selected non-secret lock, including changes to the link. Mount the parent directory when live switching is needed. A mount pinned to an old link target would hide updates.

1. Read the profile, active inventory and currently selected lock. Record the starting generation. Verify the [profile's core bundle](files.md#core-release-manifest) and hold the verified bytes through installation. Use that wheel's version, passport and socket catalog to check extension compatibility and approvals. Check profile completeness, package identities, duplicate claims and unrelated role collisions. Check each existing schema for its migration ledger. An absent enabled record never authorizes creation of a replacement table. Report missing or mismatched inputs by field or package without exposing secrets.
2. Allocate a unique unpublished generation. Build its environment at its final absolute path. Install the verified local `maxitor[core]` wheel and its pinned dependencies. Never resolve these packages from the running environment, an index or another wheelhouse. Install the approved extension wheels and resolve any additional dependencies under those pins. Refuse any attempt to replace a pinned package. Keep live source paths, installer credentials and extension secrets out of package tools. Verify installed origins, versions and payloads against the verified files and run `runtime/bin/python -m pip check`.
3. Acquire the exclusive deployment guard on a dedicated installer connection. Repeat the ledger, profile and compatibility checks against the current selected and enabled sets and actual organization rows. If the original selection changed while building, abandon the stale candidate. Include all conflicting organizations in the operator's refusal.
4. Resolve the current profile's settings. Run the [private settings operation](#private-settings-operation) for every extension under the guard. Wait for all private files to be durable. Write the lock with both verified core digests. Flush files and directories and persist a protected preparation record identifying the candidate, new roles and their settings locations. Store no credential values in this record.
5. In one provisioning transaction, use the installer's DSN, quoted identifiers and SCRAM verifiers to create each new role, its private schema and the empty `extension_migrations` table. Use the packaged ledger definition from the [schema snapshot](../data-model.md). Grant only the documented schema and ledger rights. Any failure rolls back all three objects. For an existing or recovered schema, verify the ledger, ownership and grants. If the ledger is absent, name the extension and table and stop before publication. Never change an existing password, take ownership of an unrelated role or recreate a ledger.
6. Atomically replace the selected link with a sibling link to the complete candidate. This is the setup commit. Sync the parent and release the guard. Keep previously selected files available to their pinned processes. On an uncertain completion, report the selected generation after reconciliation. Report a cleanup failure separately from a successful selection.
7. Report the selected core version, manifest and wheel digests, and extension identifiers and versions. No extension migration or activation runs during setup. A rebuilt image can reuse the prepared release at the same runtime path. Keep deployment-specific secret files on protected storage outside shareable image layers.

## Private settings operation

Setup starts a short-lived local process under the core OS account. The host fixes the trusted executable, core identity and database destination independently of the profile and candidate packages. When the accounts differ, the host must allow that specific launch without prompting. Refuse an unavailable launch or wrong effective user. No web endpoint or standing service is required.

Bind each request to the guarded selection, candidate and extension ID. Derive paths under the trusted deployment root. Send only validated settings from the new profile and the identifiers over a private channel. Keep the installer DSN, database handles and unrelated environment variables out of the process. Never pass secrets in command arguments.

| Case | Work under the core account | Result to the installer |
| --- | --- | --- |
| First installation | Generate a fresh password per new role. Prepare its [SCRAM verifier](../../../packages/maxitor/maxitor-core/maxitor/core/plugins/scram.py). | Acknowledgment and a verifier for creating that role only |
| Existing selection, including one awaiting its first start | Check ownership, mode and identity before reading the same ID's protected file from the pinned selection. Verify the saved login against the configured database as `ext_<id>`. Carry forward only `MAXITOR_EXTENSION_DB_PASSWORD`. | Success or a redacted refusal |
| Retry after provisioning committed before selection | For a new role, require the matching protected preparation record and verified ownership and grants. Prove the login from that recorded candidate under the core account. Reuse its password for the same ID. | Success or a redacted refusal |

Write fresh [private settings](files.md#generated-files) in the unpublished generation with the current profile values. Limit write access to the candidate settings location for that identity. Flush the file and its directory before acknowledging success. Never overwrite a selected file or read a password from the profile. Missing or invalid prior settings, stale identities, interrupted writes and failed credential checks abort setup. Keep the prior selection and any pending recovery material intact. Restore lost credentials from a trusted deployment. Do not emit passwords or verifiers in logs, diagnostics, locks, graphs or recovery records.

## Crash matrix

| Interruption | What a restart sees | What a retry does |
| --- | --- | --- |
| Resolution, dependency check, file write or permission failure | The prior link and credentials | Discard only verified unselected staging files and prepare again. |
| Settings transfer stops before acknowledgment | Previous settings and role password remain usable | Run the operation again from the pinned source into a fresh candidate. Never publish a partially written file. |
| Provisioning transaction fails | Previous selection, no new role, schema or ledger from the failed transaction | Retry with a complete profile. |
| Provisioning committed, link still old | Old deployment still works. A new role, schema and empty ledger may exist unused. | Verify the protected preparation record, ownership, grants, ledger and login before reusing the three objects. Stop on missing evidence and retain recovery material. |
| Link replaced, result lost | Exactly the new complete deployment | Identify the already selected release. Do not create a second role or rotate credentials. |
| Extension migration or binding fails after successful setup | The attempted start refuses readiness | Keep completed extension migrations and the previous enabled inventory. Correct the deployment and resume forward. |

Never delete a live generation during a retry. Test a hard process interruption on each side of the link replacement. An OS or storage failure that prevents reading the selected state is a refusal, never a reason to guess a release.

## Coordination with plugin operations

Use one reserved two-integer advisory lock key for this installation, distinct from the existing single-key version and organization locks. Acquire it before row claims, version, plugin or organization locks. Keep unrelated page reads out of this protocol.

| Participant | Mode and duration | Required reads |
| --- | --- | --- |
| Setup | Exclusive session lock from final comparison through publication | Selected lock, enabled projection and exact plugin versions and requirements in `enabled` or `disabled` across all organizations |
| Core startup | Exclusive session lock from selection recheck through activation | Same facts plus private migration ledgers |
| Request, retry, enable, deploy and lifecycle changes | Shared transaction lock before re-reading the affected version and changing its state | Active inventory and the currently selected lock, scoped to the organization's requested version |

Do not hold the transaction lock while downloading packages or building a frontend. Release session locks in a finalizer and close the dedicated connection on cancellation. Revalidate permissions and current state inside the writing transaction. A missing or unreadable selection for a known enabled extension prevents a positive admission.

When the selected and active releases differ, an installation must fit **both**. A selected extension cannot satisfy a requirement while it is still absent from the active release. Before queuing an install or retry, return a retryable conflict if it would violate the selected release. Recheck installed versions before core migrations.

### Queued installation and final enablement

An accepted request or retry commits `installing` and releases its transaction guard. Setup and activation ignore these rows when looking for conflicts. They never cancel, fail or wait for queued work. A failed, removed or merely offered version also contributes no requirement.

The installer reacquires the shared guard in the final deployment transaction before claiming the row. Re-read its state, exact version and requirements together with the active inventory and selected lock. Do this before writing private files, provisioning a plugin version or enabling it, even if another organization already deployed the same version. On conflict, record `failed` and the reason for this still-pending request under the claim. A stale worker must never overwrite a completed request. Hold the guard through the decision and commit.

| Order of operations | Result for an incompatible update |
| --- | --- |
| Queue insertion only | The update may proceed. The request stays in `installing` until the installer handles it. |
| Setup publishes the new selection before final plugin enablement | The installer marks the queued request `failed` against the selected release, even before activation. After activation the same incompatibility is visible in the active inventory. |
| Plugin enablement commits before setup publishes | Setup re-reads the installed version under the exclusive guard and rejects the update. Disabling the plugin keeps it installed. |

Use [controlled pauses](../quickstart.md#verify-queued-installations) to exercise each order and a compatible update. Also race two setup attempts from the same baseline and two starts of the same release.

## Startup and activation

1. The normal core migration command has already brought the core's registry and plugin tables up to date. The serving process gets `MAXITOR_CORE_DSN`, schema settings and its deployment path. It must work without the installer DSN.
2. The bootstrap launcher resolves the selection once, verifies the layout and runtime identity and starts the selected interpreter in isolated mode before importing the server. Pass the resolved generation explicitly and keep the stable selection path for compatibility checks. Avoid recursive launches. If selection changes before acquiring the guard, refuse this attempt and restart against the newly selected generation.
3. In the application's lifespan, after opening core resources and before yielding readiness, take the guard and read the enabled identities even when the directory is absent. An empty inventory and no configured deployment allow the existing startup. A missing previously enabled identity, broken configured directory, malformed lock or missing private setting stops startup. A package installed outside the selection stays invisible. Injected test storage must support the same checks when configured.
4. Validate every candidate before importing any extension. Compare the current core, snapshot of approvals, all socket claims, private files, wheel digests, installed origins and payloads. Recheck plugin compatibility, role/schema availability and migration history. Under each extension login require its existing ledger even on the first start. A missing table stops startup before any import or migration. Never initialize or repair a ledger here. A single failure rejects the set. Load only verified entry points and prepare the private [execution context](sockets.md).
5. An empty ledger means no migration has committed. Run each extension's pending SQL under its own role in file order. Record each digest and release floor in the same transaction as the change. Validate the ledger on each restart. Complete migrations before connecting. During updates drain older serving and worker processes before advancing their data. This design makes no rolling-upgrade guarantee.
6. Bind in stable identifier order after validating the entire set. If a binding fails, unwind already opened bindings in reverse order and close resources. Record all successfully enabled versions in one core transaction only when all bindings succeed. Release the guard, then yield readiness. Shutdown closes bindings and resources. Restart never installs packages or provisions database roles.

The server, installer and worker use the same underlying admission rules. An extension may never acquire the installer connection. An action receives its declared connections and context, never environment access or the loader's registry.
