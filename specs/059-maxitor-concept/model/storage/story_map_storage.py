from __future__ import annotations

from domains.story_map.initiative_core_entity import InitiativeCoreEntity
from domains.story_map.initiative_kind_enum_entity import InitiativeKindEnumEntity
from domains.story_map.plan_step_core_entity import PlanStepCoreEntity
from domains.story_map.release_slice_core_entity import ReleaseSliceCoreEntity
from domains.story_map.story_map_core_entity import StoryMapCoreEntity
from domains.story_map.story_map_stage_core_entity import StoryMapStageCoreEntity
from domains.story_map.user_story_core_entity import UserStoryCoreEntity

from aoa.action_machine.intents.entities import entities
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources import BaseStorage


@meta(description="Stores the map, stages, slices, initiatives, stories and plan steps")
@entities(
    StoryMapCoreEntity,
    StoryMapStageCoreEntity,
    ReleaseSliceCoreEntity,
    InitiativeKindEnumEntity,
    InitiativeCoreEntity,
    UserStoryCoreEntity,
    PlanStepCoreEntity,
)
class StoryMapStorage(BaseStorage):
    """Stores the map, stages, slices, initiatives, stories and plan steps."""
