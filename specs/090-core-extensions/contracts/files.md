# Extension files and command line

[Plan](../plan.md) · [Socket contracts](sockets.md) · [Publication](deployment.md)

All examples describe proposed contracts. Read YAML as data with unique keys, closed objects and explicit value types. Reject absolute or escaping archive paths, duplicate archive members, symlinks, ambiguous entry points and unsafe identifiers before executing code. Match the [existing wheel reader](../../../packages/maxitor/maxitor-core/maxitor/core/plugins/wheel.py) at 200 MiB expanded and 256 KiB per YAML file. Test each bound and the first size over it.

## Package and passport

One extension per wheel. The distribution supplies one entry in the `maxitor.extensions` entry-point group. Its name equals the extension identifier. The example maps `probe` to `maxitor_probe:bind`. Read entry-point metadata without importing it. Locate exactly one `maxitor-extension.yaml` in the owning package. Interpret migrations relative to that file.

```yaml
id: probe
version: "1.0.0"
core: ">=4.22,<5"
database:
  migrations: migrations/
settings:
  - name: MAXITOR_PROBE_LABEL
    secret: false
  - name: MAXITOR_PROBE_KEY
    secret: true
sockets:
  probe-read: [version]
```

- The SDK ships `extension-passport-1.schema.json`. Use the issue's field names. `id` matches `^[a-z][a-z0-9_]{0,58}$` so `ext_` plus the key fits the database identifier budget. Reserve `maxitor`. Reject collisions with deployment paths, configured schemas, existing roles and unrelated packages before provisioning.
- Use a three-component release version matching wheel metadata and a nonempty core range validated by the same SDK parser as plugins. Check the normalized distribution name against the profile. No extension-selected database name or role.
- Setting names are unique uppercase environment identifiers. All values are required. Preserve strings, reject missing or empty values, malformed entries and duplicate definitions. No setting can override core or installer credentials. Parse into a private mapping without exporting into the process environment.
- Each socket key names a contract. A list contains distinct named requests, while `{}` requests a connection without additional rights. Omitting a socket grants nothing. A connection itself needs approval even when the request is empty.
- Inspect the importable sources in the wheel. Resolve aliases, imports from a parent, relative paths and literal dynamic imports. Refuse core imports outside `maxitor.core.extension_api` and its descendants, including prefix lookalikes. Diagnose unanalyzable loaders, code that shadows host packages, startup hooks and opaque extension payloads instead of claiming to verify them. This author check cannot guarantee isolation from trusted in-process code.

## Complete profile

```yaml
core:
  manifest: releases/maxitor-4.22.0/manifest.json
  sha256: "1111111111111111111111111111111111111111111111111111111111111111"
extensions:
  - id: probe
    package: maxitor-extension-probe
    version: "1.0.0"
    wheel: wheels/maxitor_extension_probe-1.0.0-py3-none-any.whl
    sha256: "0000000000000000000000000000000000000000000000000000000000000000"
    sockets:
      probe-read: [version]
    settings:
      MAXITOR_PROBE_LABEL: "stand"
      MAXITOR_PROBE_KEY:
        env: PROBE_KEY
```

Both digests illustrate the required shape. The [stand fixture](../quickstart.md) computes them from the exact manifest bytes and the extension wheel respectively. Resolve the manifest, extension wheels and secret file references relative to the profile directory. A secret has exactly one reference, `{env: PROBE_KEY}` or `{file: private/probe-key}`. The reader must not echo the value or a rejected input line. Ordinary values are strings. Unknown settings and inline secrets fail setup.

No duplicate identifiers or normalized package names. The selected set includes every previously published or enabled identity. Each approval is local to one identity. Requests must be a subset of the profile and contract. Extra approved rights cannot be used unless requested. Both `core` and `extensions` are required. `extensions: []` is valid for an unused installation with a complete core selection. Starting without a configured deployment still needs no profile.

The main profile and passport keep `probe-read: [version]` through 1.1.0. The [update approval test](sockets.md#update-approval-test) has its own host manifest, 1.1.0 wheel and profiles under a separate root.

## Core release manifest

The release builder prepares a local bundle for the target Python and platform before setup. The administrator pins its manifest in the profile. Require `core.sha256` to be a 64-digit lowercase hexadecimal digest. Verify it over the raw manifest bytes before parsing them as UTF-8 JSON. Reject duplicate keys and unknown fields.

| Field | Required value |
| --- | --- |
| `format` | Integer `1` |
| `core` | One wheel record for `maxitor` |
| `dependencies` | An array with one record per direct and transitive dependency of `maxitor[core]` for this target, including the SDK and AOA packages |

Each record contains exactly `package`, `version`, `wheel` and `sha256`. Require a unique normalized distribution name, an exact version, a local wheel path relative to the manifest directory and a 64-digit lowercase hexadecimal SHA-256. Reject absolute paths, links and paths outside the bundle. Compare each wheel's digest, distribution name and version with its record. Check the full dependency set for the target, including applicable extras and markers. Reject missing pins, incompatible versions and duplicate distributions before installing anything.

Read the passport and catalog from the verified Maxitor wheel using the [same wheel checks as author review](#target-core-for-author-checks). The manifest supplies the target version. Only these verified files can satisfy core requirements. Keep the approved input bundle separate from the generated deployment.

## Generated files

`MAXITOR_EXTENSIONS_DIR` resolves to a single deployment folder. Setup owns its contents. The loader never scans installed entry points to discover additional extensions.

```text
current -> releases/<generation>/extensions
releases/<generation>/
  runtime/                      isolated core environment
  extensions/
    extensions.lock
    probe/
      maxitor-extension.yaml
      maxitor_extension_probe-1.0.0-py3-none-any.whl
      probe.env
```

`extensions.lock` is generated in deterministic identifier order. Its version 1 document has `format`, `generation`, `core_version`, `core_manifest_sha256`, `core_wheel_sha256` and `extensions`. Record the verified manifest and Maxitor wheel digests so two builds of one version remain distinguishable. Restart needs no access to the input bundle. Each entry repeats `id`, `package`, `version`, the wheel basename and `sha256`, with `sockets` holding the operator's approvals. Keep a single supported encoding, UTF-8 JSON with `format: 1`, a unique generation key and an array of entries. No settings or secret references enter the lock. Compare the deployed passport to the one in the verified wheel. Never infer approvals from a replacement passport.

`<id>.env` holds only that extension's resolved settings and a reserved `MAXITOR_EXTENSION_DB_PASSWORD`. Use one `NAME=<JSON string>` per line with UTF-8 encoding and no shell evaluation or interpolation. The [private settings operation](deployment.md#private-settings-operation) creates each new file under the core account with mode `0600` in a private directory. Only the role password carries over. Resolve the other values from the new profile. The reserved key cannot be supplied by a profile or passport. Reject unsafe ownership, group/world access and symbolic links in the payload. Installer and other admission checks can read only the non-secret lock when needed. Keep the link and deployment parent under trusted operator control.

## Commands

| Invocation | Inputs and effect |
| --- | --- |
| `maxitor extension check <wheel> --core <version> [--core-wheel <path>]` | Check the extension against the [selected core](#target-core-for-author-checks). Require its own supported `extension-sockets.yaml` catalog. Reject a missing or invalid catalog. |
| `maxitor setup --profile <file>` | Noninteractive. Use `MAXITOR_EXTENSIONS_DIR` and `MAXITOR_INSTALLER_DSN` at deployment. Read the [core manifest](#core-release-manifest) pinned by the profile and select one release as described in [deployment](deployment.md). No web route. |
| `maxitor-core migrate` | Existing command for the core's own schema, including the platform registry. Needs the ordinary core DSN. |
| `maxitor-core serve` | Resolve and pin the selected environment, perform startup checks and activate before readiness. Never run setup. |
| `maxitor plugin check <project> --core <version> [--core-wheel <path>] [--extension <id>=<version>]…` | Check the plugin project against the [selected core](#target-core-for-author-checks). Each `--extension` adds one simulated release. The default inventory is empty. Reject duplicate identifiers. |

Follow the current launcher convention. Exit 0 means success, 1 means a rejected target, package or deployment, 2 means invalid command usage or missing extra. A refusal names the operation, affected package, violated condition and safe expected/actual values. For instance, `permission_denied: probe requires probe-read.version, missing from profile`. Never print secret input, database URLs, raw subprocess environments or credentials. No implicit download of an extension from a plugin's declaration.

### Target core for author checks

Both commands select one build before deciding compatibility. They need no network or database. Read package data without installing the wheels or importing their code.

1. With `--core-wheel`, take all core data from the specified local wheel, even if the installed version matches. Require one distribution with normalized name `maxitor` and a `METADATA` version equal to `--core` under the SDK's version rules. A missing file, invalid wheel or mismatch exits 1. Report the reason and both values when available. Never retry against the installed package.
2. Without the option, use the installed `maxitor` distribution only when its version matches `--core`. Otherwise exit 2, name both versions and request `--core-wheel`.
3. Read `maxitor/core/maxitor-core.yaml` from the selected build. Validate the passport identity, supported format, `reads` and `sdk`. Take the version from that build's distribution metadata. Missing or invalid data exits 1. The extension check also requires this build's socket catalog. A valid older core passport suffices for a plugin check.
