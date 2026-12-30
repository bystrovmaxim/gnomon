from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Annotated

from pydantic import Field

from aoa.action_machine.domain import AssociationMany, AssociationOne, BaseCoreEntity, Inverse, NoInverse
from aoa.action_machine.intents.entity import entity
from domains.backbone.business_area_core_entity import BusinessAreaCoreEntity
from domains.organization.user_core_entity import UserCoreEntity

from .story_map_domain import StoryMapDomain

if TYPE_CHECKING:
    from .user_story_core_entity import UserStoryCoreEntity


@entity(
    description="A stage groups stories under one business function on its boundary's map.",
    domain=StoryMapDomain,
)
class StoryMapStageCoreEntity(BaseCoreEntity):
    """
    AI-CORE-BEGIN
    ROLE: A stage groups user stories on the map.
    CONTRACT: The business function determines the stage's boundary and map. Its name and
        left-to-right position are local to the function. An optional assignee belongs to that organization.
    INVARIANTS: A story can move between stages in the same boundary without changing its identity.
        Move the stage to a replacement function or delete the stage before releasing its reference.
    AI-CORE-END
    """

    id: str = Field(description="Stage id")
    name: str = Field(description="Stage name within its business function")
    position: int = Field(description="Position within this function, starting at zero on the left", ge=0)

    business_area: Annotated[
        AssociationOne[BusinessAreaCoreEntity],
        NoInverse(),
    ] = Field(description="The business function that places this stage on its boundary's map")

    user_stories: Annotated[
        AssociationMany[UserStoryCoreEntity],
        Inverse(UserStoryCoreEntity, "stage"),
    ] = Field(description="The stories currently placed under this stage")

    owner: Annotated[
        AssociationOne[UserCoreEntity] | None,
        NoInverse(),
    ] = Field(default=None, description="User from the same organization responsible for this stage, if appointed")

    created_at: datetime = Field(description="When the record was created")
    updated_at: datetime | None = Field(default=None, description="When the record last changed, if ever")
