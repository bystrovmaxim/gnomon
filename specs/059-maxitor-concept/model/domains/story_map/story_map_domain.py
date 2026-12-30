from __future__ import annotations

from aoa.action_machine.domain import BaseDomain


class StoryMapDomain(BaseDomain):
    """The boundary's story map: user stories under the backbone, their plans and initiatives. Depends on all other plugins."""

    name = "story_map"
    description = "The boundary's story map with stages, release slices, initiatives, user stories and plan steps"
