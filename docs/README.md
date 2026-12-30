# Documentation

How-to guides for Maxitor and its tools. Each package also has its own README: [Maxitor](../packages/maxitor/README.md), [`graph-builder`](../packages/maxitor/tools/graph-builder/README.md), [`repo-graph-port`](../packages/maxitor/tools/repo-graph-port/README.md), [Maxitor core](../packages/maxitor/maxitor-core/README.md), [`maxitor-plugin-sdk`](../packages/maxitor-plugin-sdk/README.md) and the [Open Gnomon Protocol](../packages/open-gnomon-protocol/README.md).

## Design system

Open the [Maxitor design system](design-system/README.md) to try the controls used in Maxitor and its plugins. Start with a task such as filtering a list by author. The [review guide](design-system/review.md) explains how to reuse a control, propose missing behavior and check the result on desktop and phone.

## Diagrams

- [Set up the shared graph viewer and run the five examples](../packages/gnomon-graph-viewer/docs/setup.md)
- [Drawing API, payloads and defaults](../packages/gnomon-graph-viewer/docs/api.md)
- [Connect a plugin to Now, the camera, Follow and cards](../packages/gnomon-graph-viewer/docs/maxitor.md)
- [Add a diagram family to the library](../packages/gnomon-graph-viewer/docs/adding-a-diagram.md)

## Plugins

- [The plugin concept](plugins/concept.md) — what a Maxitor plugin is and how it lives in the core: the passport, compatibility, delivery, the database, one sign-in, the frame, rooms, the lifecycle, the rules, and an example plugin.
- [Versioned storage](plugins/versioned-storage.md) — how tables, versions and time are kept so that any past moment reads by the same actions as the present, shown on the template's notes.
- [Write a Maxitor plugin: a tutorial](plugins/tutorial/index.md) — the plugin template, chapter by chapter, each ending with something that runs.
- [Connect two plugins](plugins/tutorial/17-depending-on-another-plugin.md) — let a plugin work on its own, call a second plugin when available or attach a page under one of its items.
- [The history of a page](plugins/history.md) — what a page gives the time scale, what its actions answer and what the core tells it back.
- [Which version brings what](plugins/compatibility.md) — compatible core, SDK and panel versions for plugin dependencies, events and the time scale.

## Core extensions

For organization events, start with the [installation walkthrough](extensions/events/setup.md). The [plugin author guide](extensions/events/plugins.md) covers sending and receiving. [Event Log](extensions/events/journal.md) shows the result. [Operations](extensions/events/operations.md) explains how to recover a blocked queue.

- [Writing an extension](extensions/tutorial/index.md) — build a wheel from an empty directory, request one private read, test its limits and update the extension without losing data.
- [Making a socket in the core](extensions/making-a-socket.md) — define a private operation, its callers, permissions, capacity and tests.
- [Recording organization events](extensions/events/index.md) — send and receive typed events through the SDK, review journal access, run delivery and verify recovery after a lost reply.
- [Running an extension on the local stand](how-to/run-the-core-locally.md#run-a-core-extension) — prepare the exact core build, approve a profile, verify the selection and recover from an interrupted update.

## How-to guides

- [Set up versions and graphs](how-to/graph-setup.md) — the setup wizard of `graph-builder`, for a project in any language.
- [Run repo-graph-port](how-to/run-the-repo-graph-port.md) — serve a graph's history from its repository.
- [Run Maxitor core locally](how-to/run-the-core-locally.md) — sign in, register an organization and open its frame on your machine.
- [Use the time scale](how-to/use-the-time-scale.md) — read any page at a past moment, compare two moments, follow one element through both.
- [Open a graph's history](how-to/open-a-graph-history.md) — read the versions of a service's graph in Maxitor.
- [Compare two versions](how-to/compare-two-versions.md) — what changed between two versions, on every diagram.
- [Read the full graph as a map](how-to/read-the-full-graph-map.md) — the map of areas, bundles and close-ups.
- [Read a diagram without zooming](how-to/read-a-diagram-without-zooming.md) — the card every element shows under the pointer.

Learning AOA itself, including the tutorial chapter that opens an AOA service in Maxitor, lives in the [AOA documentation](https://github.com/bystrovmaxim/aoa/blob/main/docs/index.md).
