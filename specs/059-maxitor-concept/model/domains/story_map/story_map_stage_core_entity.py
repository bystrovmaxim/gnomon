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
    description="A stage of the story map within one business area",
    domain=StoryMapDomain,
)
class StoryMapStageCoreEntity(BaseCoreEntity):
    """
    AI-CORE-BEGIN
    ROLE: A stage groups user stories on the map.
    CONTRACT: Each stage references one business area. Its position orders it from left to
        right within that area. The area's boundary determines which map displays the stage.
    INVARIANTS: A story can move between stages without changing its identity.
    AI-CORE-END
    """

    id: str = Field(description="Stage id")
    name: str = Field(description="Stage name")
    position: int = Field(description="Place inside the business area, counting from the left", ge=0)

    business_area: Annotated[
        AssociationOne[BusinessAreaCoreEntity],
        NoInverse(),
    ] = Field(description="The business area this stage appears under")

    user_stories: Annotated[
        AssociationMany[UserStoryCoreEntity],
        Inverse(UserStoryCoreEntity, "stage"),
    ] = Field(description="The stories currently placed under this stage")

    owner: Annotated[
        AssociationOne[UserCoreEntity] | None,
        NoInverse(),
    ] = Field(default=None, description="The user responsible for this stage, if appointed")

    created_at: datetime = Field(description="When the record was created")
    updated_at: datetime | None = Field(default=None, description="When the record last changed, if ever")
