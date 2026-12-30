from __future__ import annotations

from aoa.action_machine.domain import BaseEnumEntity, value
from aoa.action_machine.intents.entity import entity

from .story_map_domain import StoryMapDomain


@entity(description="Initiative kinds; for now there is one — PR/FAQ", domain=StoryMapDomain)
class InitiativeKindEnumEntity(BaseEnumEntity):
    """The dictionary of initiative kinds: the format in which an initiative explains why its stories are done."""

    PR_FAQ = value(code="pr_faq", display_name="PR/FAQ")
