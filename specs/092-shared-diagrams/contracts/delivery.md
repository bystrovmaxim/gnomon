# Contract · Packaging and independent library versions

[Plan](../plan.md) · [Fixtures](fixtures.md) · [Evidence](verification.md)

## Release inputs and checks

1. Give `packages/gnomon-graph-viewer` its own Node package, `version.toml` with `kind = "package"` and `driver = "node"`, changelog, public API major, lock, tests and browser build evidence. Use exact compatible versions for consumers. Treat R1 and R2 as two real immutable, API-compatible builds with distinct version and content digest. Include an observable release identifier in each build. Both must render the same reference data.
2. Use a single release manifest for the package metadata, sources, styles, types, workers, fonts, icons and other drawing assets. List each safe relative path once with the SHA-256 of its exact bytes. Sort by UTF-8 path bytes and SHA-256 hash the compact UTF-8 JSON list of `[path, lowercase hex digest]` pairs without trailing whitespace. Exclude the manifest itself, generated digests and build outputs. Reject unsafe paths, symlinks or a changed file set.
3. Each consumer keeps `renderer.lock.json` naming the package, version, contract major and digest. Verify against a trusted release manifest outside the submitted archive, then bind the wheel's own SHA-256 to the reviewed catalog entry. A wheel cannot approve its own modified pin. Validate the extracted file set twice from clean builds and from the installed artifact. Keep the approved R1 library inputs for the repeat build of A.
4. Vite resolves the exact local package from its lock. Ensure all local input paths are present in [Docker builds](../../../packages/maxitor/maxitor-web/Dockerfile), [release builds](../../../.github/workflows/publish.yml) and source distributions. Test direct `vite build`. Move existing probes to the canonical sources.
5. Stage the selected sources under each fixture's `web/vendor/gnomon-graph-viewer` before packaging. Import them by relative paths. Include `web/renderer.lock.json`, runtime production dependencies and a consistent npm lock at the frontend root. Carry all required private test resources in both wheel and sdist. Share a maintained shell and page source at packaging time. No imports from another plugin, build-time checkout paths, new `@maxitor/*` package, external file links, remote renderer or prebuild hook.
6. Use the [existing frontend checks](../../../packages/maxitor/maxitor-core/maxitor/core/plugins/frontend_build.py), [normal isolated build](../../../packages/maxitor/maxitor-core/maxitor/core/plugins/frontend_builder.py) and [wheel validation](../../../packages/maxitor/maxitor-core/maxitor/core/plugins/wheel.py). Keep `@maxitor/panel` and `@maxitor/tokens` supplied by the platform. Review the minimum runtime dependency closure of both example locks via [the allowlist generator](../../../scripts/make_npm_list.py). Check Sigma and its two node packages, Graphology and its types and utilities, `events`, Graphviz WASM and any required styling imports. Never authorize the whole viewer development lock. Require `npm ci --ignore-scripts` and the existing offline Next build.
7. Verify that the installed examples can load the production token files, including `status-disks.js` and its declarations. Include the SDK-generated event contract and service export in each plugin wheel. Enforce the existing expanded size limit. Run built pages through the gateway for each plugin. Bundle a self-contained worker and its WASM dependencies or serve required assets through authorized paths. Verify an unchanged gateway policy, correct MIME, no missing nested worker chunks and no Vite-only asset query in Next.

## Catalog separation

Use the existing [local publication step](../../../scripts/core_stand_events.py) and [demo identity check](fixtures.md#demo-package-identity) only for the two diagram wheels. Keep installation manual. Check A alone, B alone and both together in clean local test contexts. Inspect the normal production catalog locally for zero diagram offers. Do not connect to production.

## Independent library builds

Use the distributed example sources, their normal locked frontend build and two compatible releases of `gnomon-graph-viewer`. Work in temporary directories outside the checkout. Keep the plugin code and the two graph inputs fixed. Only A's `web/renderer.lock.json` and the corresponding library files under `web/vendor/gnomon-graph-viewer` vary.

| Step | Diagrams A | Diagrams B |
| --- | --- | --- |
| Build both examples | R1 | R1. Save this output and its digest. |
| Stage R2 in A and rebuild A | R2 | Reuse the original R1 output. |
| Restore the original pin and files in A and rebuild A | R1 | Reuse the original R1 output. |

Open each built example with the same permitted fixture data at each step. Read the [release identity](viewer.md#public-boundary) from the loaded library. Compare it with the approved version and source digest and check the invitation relationships on both revisions. Confirm B's output digest stays unchanged. For rebuilt A compare the library contents and drawings independently of generated frontend build IDs.

Use the existing integrity test to reject a modified asset with an unchanged pin before bundling. Keep the comparison local to the builds. It requires no publication, installation changes or running event services.
