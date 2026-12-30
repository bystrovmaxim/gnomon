---
name: maxitor-ui-author
description: Design, mock up or implement a Maxitor screen or shared control. Use for page requests, mockups, plugin interfaces and changes to existing UI, including implementation of an approved screen.
---

# Build a Maxitor interface

Start with the [catalog](../../../docs/design-system/README.md) and follow the [shared procedure](../../../docs/design-system/review.md) for this stage of work. Use it during planning and when going straight to a short change.

- Find the production owners, examples and supported states. Map each interaction to an entry, variant or composition. Check existing consumers. Keep page content on the canvas and shared frame controls in their host slots.
- If a behavior is missing, show the maintainer an isolated proposal with alternatives, ownership, states and sizes. Keep pending or declined candidates out of screens. After explicit component approval, supply shared code, a working catalog entry, usage documentation and current passing tests before first use in a mockup.
- Show each interactive screen on desktop and phone, including nested frames and dialogs. For an implementation request, locate the matching screen approval in the feature specification and verify the current revision for each applicable pair before making production edits. A request that calls a screen approved still requires this check.
- Verify the result against the approved example, including existing consumers, keyboard and phone behavior. Record results in the feature's verification file. Reopen changed scopes and obtain separate running acceptance where required. Keep product terminology and commands in the guide.
