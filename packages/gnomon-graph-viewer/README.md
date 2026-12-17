# Gnomon graph viewer

Maxitor uses one TypeScript package to draw the graph map, entity relationships, use cases, lifecycles and events. React 19 comes from the host. The host chooses the source, permissions and revisions and resolves typed reads. The library owns the drawing inside its region.

- [How to add a diagram family](docs/adding-a-diagram.md)
- [Drawing entry](src/index.ts) and [host bindings](src/panel.ts)
- [Release history](CHANGELOG.md)

## Develop in the repository

Use Node 22 and the adjacent `maxitor-tokens` package. From this directory run the following commands.

```sh
npm ci --ignore-scripts
npm run check
npm test
node scripts/release.mjs --check ../maxitor/maxitor-web/client/renderer.lock.json
```

The viewer consumes the TypeScript sources. A build checks the package against the viewer's reviewed release pin. The browser loads the layout engines when it needs them. An ERD uses its layout worker even when the same page displays a pair of revisions.
