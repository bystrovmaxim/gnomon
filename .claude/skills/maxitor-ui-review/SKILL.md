---
name: maxitor-ui-review
description: Review a Maxitor screen, mockup, shared control or UI code change. Use for design reviews, implementation comparisons and pull requests that touch plugin or core interfaces.
---

# Review a Maxitor interface

Use the [catalog](../../../docs/design-system/README.md) and [shared review procedure](../../../docs/design-system/review.md). Start from the change and identify owners, existing variants, consumers, states and sizes independently of the submitted checklist.

1. Trace each control to its shared implementation. Check the existing equivalent before accepting an addition. Check that the component approval, documented working example and passing tests precede its first use. Check each consuming screen's approval independently against the current revision. A planned approval step can be appropriate during planning. Missing evidence blocks completed work.
2. Open each affected mockup and the corresponding running screen at the same size, data, mode and camera. Inspect nested frames, sheets and dialogs. Try keyboard focus, touch, absent signs, empty results and recovery. Confirm canvas and fixed controls move correctly. Include prior consumers of changed definitions.
3. Run the applicable checks from the guide and examine manual evidence. Report each discrepancy with path or entry, expected behavior, observation, reproduction, owner and required correction. Identify pending maintainer decisions, stale evidence and untested states. Never create an approval from a passing check.
