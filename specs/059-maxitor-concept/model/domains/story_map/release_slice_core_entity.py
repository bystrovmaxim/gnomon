from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING, Annotated

from pydantic import Field

from aoa.action_machine.domain import AssociationMany, AssociationOne, BaseCoreEntity, Inverse, NoInverse
from aoa.action_machine.intents.entity import entity
from domains.organization.user_core_entity import UserCoreEntity

from .story_map_domain import StoryMapDomain

if TYPE_CHECKING:
    from .story_map_core_entity import StoryMapCoreEntity
    from .user_story_core_entity import UserStoryCoreEntity


@entity(
    description="A horizontal slice of the user story map: a portion of value, for example an MVP or Release 2",
    domain=StoryMapDomain,
)
class ReleaseSliceCoreEntity(BaseCoreEntity):
    """
    AI-CORE-BEGIN
    ROLE: A horizontal slice of the map below the backbone: which stories under all the stages make up one portion of value.
    CONTRACT: Belongs to exactly one map and has its place from top to bottom. It holds zero or more
        stories, and every story lies in at most one slice.
    INVARIANTS: It is not a code version. A container's version (version.toml, a GitHub Release) is
        another idea: one slice holds work in many containers with their own versions.
    AI-CORE-END
    """

    id: str = Field(description="Release slice id")
    name: str = Field(description="Slice name, for example MVP or Release 2")
    goal: str = Field(description="The slice's goal: what people will get when its stories are done")
    position: int = Field(description="The slice's place on the map, counting from the top", ge=0)
    target_date: date | None = Field(default=None, description="The slice's target date; empty if none is set")

    story_map: Annotated[
        AssociationOne[StoryMapCoreEntity],
        Inverse(StoryMapCoreEntity, "release_slices"),
    ] = Field(description="The map the slice lies on")

    user_stories: Annotated[
        AssociationMany[UserStoryCoreEntity],
        Inverse(UserStoryCoreEntity, "release_slice"),
    ] = Field(description="The stories planned for this slice")

    owner: Annotated[
        AssociationOne[UserCoreEntity] | None,
        NoInverse(),
    ] = Field(default=None, description="The user who owns the slice; empty until an owner is appointed")

    created_at: datetime = Field(description="When the record was created")
    updated_at: datetime | None = Field(
        default=None, description="When the record last changed; empty if it has not changed yet"
    )
