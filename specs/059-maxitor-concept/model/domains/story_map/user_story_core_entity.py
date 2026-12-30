from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Annotated

from pydantic import Field

from aoa.action_machine.domain import (
    AssociationOne,
    BaseCoreEntity,
    BaseStateEntity,
    CompositeMany,
    Inverse,
    Lifecycle,
    NoInverse,
    value,
)
from aoa.action_machine.intents.entity import entity
from domains.landscape.software_system_core_entity import SoftwareSystemCoreEntity
from domains.organization.user_core_entity import UserCoreEntity

from .story_map_domain import StoryMapDomain

if TYPE_CHECKING:
    from .initiative_core_entity import InitiativeCoreEntity
    from .plan_step_core_entity import PlanStepCoreEntity
    from .release_slice_core_entity import ReleaseSliceCoreEntity
    from .story_map_stage_core_entity import StoryMapStageCoreEntity


class UserStoryStateEntity(BaseStateEntity):
    """A user story's state: from an idea on the map to a done or rejected story."""

    sort_order: int = Field(default=0, description="Display order of the states")

    BACKLOG = value(code="backlog", display_name="Idea", sort_order=1)
    ELABORATION = value(code="elaboration", display_name="In elaboration", sort_order=2)
    READY = value(code="ready", display_name="Ready", sort_order=3)
    IN_PROGRESS = value(code="in_progress", display_name="In progress", sort_order=4)
    DONE = value(code="done", display_name="Done", sort_order=5)
    REJECTED = value(code="rejected", display_name="Rejected", sort_order=6)


class UserStoryLifecycle(Lifecycle[UserStoryStateEntity]):
    """
    The user story lifecycle: which states exist and which moves between them are allowed.

    An idea is written on the map, gets a Software System and a plan on mob elaboration,
    becomes ready, is done and becomes done. A story can be rejected at any step before the
    end. From elaboration it can go back to the ideas, and from ready and from in progress back
    to elaboration if the plan had to be revised.
    """

    _template = (
        Lifecycle()
        .state(UserStoryStateEntity.BACKLOG)
        .to(UserStoryStateEntity.ELABORATION, UserStoryStateEntity.REJECTED)
        .initial()
        .state(UserStoryStateEntity.ELABORATION)
        .to(UserStoryStateEntity.READY, UserStoryStateEntity.BACKLOG, UserStoryStateEntity.REJECTED)
        .intermediate()
        .state(UserStoryStateEntity.READY)
        .to(UserStoryStateEntity.IN_PROGRESS, UserStoryStateEntity.ELABORATION, UserStoryStateEntity.REJECTED)
        .intermediate()
        .state(UserStoryStateEntity.IN_PROGRESS)
        .to(UserStoryStateEntity.DONE, UserStoryStateEntity.ELABORATION, UserStoryStateEntity.REJECTED)
        .intermediate()
        .state(UserStoryStateEntity.DONE)
        .final()
        .state(UserStoryStateEntity.REJECTED)
        .final()
    )


@entity(
    description="One user story on the map: who wants to do what and why",
    domain=StoryMapDomain,
)
class UserStoryCoreEntity(BaseCoreEntity):
    """
    AI-CORE-BEGIN
    ROLE: One user story under a stage on the map.
    CONTRACT: A story belongs to exactly one stage at a time and keeps its identity when moved.
        It may point to the Software System where the requirement arises. On mob
        elaboration it is split into plan steps, and each step points to its container. The state
        follows UserStoryLifecycle.
    INVARIANTS: The steps' containers do not have to belong to the story's Software System: a story of
        one product may need work in a container of another, and this makes cross-product impact
        visible. "Ready" — only with a Software System and at least one step; "done" — only when all
        steps are done.
    AI-CORE-END
    """

    id: str = Field(description="User story id")
    title: str = Field(description="Short title of the story")
    text: str = Field(description="The story itself: who wants to do what and why")
    position: int = Field(
        description="Place in the stage × release slice cell, counting from the top, by priority", ge=0
    )
    status: UserStoryLifecycle = Field(description="The story's state: from an idea to done or rejected")

    stage: Annotated[
        AssociationOne[StoryMapStageCoreEntity],
        Inverse(StoryMapStageCoreEntity, "user_stories"),
    ] = Field(description="The current stage of this story on the map")

    owner: Annotated[
        AssociationOne[UserCoreEntity] | None,
        NoInverse(),
    ] = Field(default=None, description="The user who owns the story; empty until an owner is appointed")

    software_system: Annotated[
        AssociationOne[SoftwareSystemCoreEntity] | None,
        NoInverse(),
    ] = Field(
        default=None,
        description="The Software System where the story's requirement arises; empty until mob elaboration",
    )

    plan_steps: Annotated[
        CompositeMany[PlanStepCoreEntity],
        Inverse(PlanStepCoreEntity, "user_story"),
    ] = Field(description="The story's plan steps in order; they appear on mob elaboration")

    release_slice: Annotated[
        AssociationOne[ReleaseSliceCoreEntity] | None,
        Inverse(ReleaseSliceCoreEntity, "user_stories"),
    ] = Field(default=None, description="The release slice the story is planned for; empty until it is planned")

    initiative: Annotated[
        AssociationOne[InitiativeCoreEntity] | None,
        Inverse(InitiativeCoreEntity, "user_stories"),
    ] = Field(default=None, description="The initiative the story is done for; empty if there is none")

    created_at: datetime = Field(description="When the record was created")
    updated_at: datetime | None = Field(
        default=None, description="When the record last changed; empty if it has not changed yet"
    )
