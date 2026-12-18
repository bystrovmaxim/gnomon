# Dashboard

Dashboard 1.0.0 is a standalone Maxitor plugin. **Overview** works immediately. When the same organization also enables Notes 0.21.0, a member can open **Notes → an item → Dashboard** after Draft and Published. The page shows the item's title at the selected moment. Dashboard has no tables, never requests note bodies and stores no copy of the title.

## Install from the marketplace

Use Maxitor 4.25.0 with the local offers, SDK 2.2 and the core's panel 0.19.0. Open Settings → Plugins → Marketplace. Install Dashboard first to see Overview alone, or install Notes first and create two items. Notes requires the events extension in the range `>=1.4,<2`. Dashboard has no extension requirement.

Review the second install. The preview shows the connection and the item page separately. Cancel to keep the first plugin alone. Confirm to make the page available under each readable item. Disabling Notes leaves Overview available. Enabling it restores the page once. Disabling Dashboard leaves the original Notes pages intact.

## Reuse the example

The [passport](src/maxitor_dashboard/maxitor-plugin.yaml) declares the Notes ID, its short name and a version range. The [navigation](src/maxitor_dashboard/navigation.yaml) attaches `item-dashboard` to `notes:item`. The [gateway resource](src/maxitor_dashboard/provider_gateway.py) sends the original caller's bearer to the public gateway. The [read action](src/maxitor_dashboard/actions/read_item_action.py) checks both flags, follows authorized pages and checks again before returning only `key` and `title`.

For API-only use, keep the dependency, omit the foreign navigation node and use the resource from an independent action. Check `available` there. The shipped contextual action deliberately requires its attachment too. It returns 404 for an inaccessible item. A temporary interruption gives 502 and the page offers Retry. The provider remains responsible for item permissions.

From the repository root, with the workspace installed and Docker available, check the project and build its frontend.

```bash
uv run --frozen maxitor plugin check packages/maxitor-plugin-dashboard --core 4.25.0
uv run --frozen maxitor plugin build packages/maxitor-plugin-dashboard --core 4.25.0
```

The [author walkthrough](../../docs/plugins/tutorial/17-depending-on-another-plugin.md) also works from the source archive and wheels outside the repository. It includes the required variant, the API-only variant, wheel checks, expected refusals and both installation orders. See the [public API](../../docs/plugins/core-api.md#discover-a-connection) and [access rules](../../docs/plugins/responsibilities.md#connecting-two-plugins).
