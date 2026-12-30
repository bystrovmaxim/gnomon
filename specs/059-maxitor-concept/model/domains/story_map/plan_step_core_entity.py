from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Annotated

from pydantic import Field

from aoa.action_machine.domain import (
    AssociationOne,
    BaseCoreEntity,
    BaseStateEntity,
    Inverse,
    Lifecycle,
    NoInverse,
    value,
)
from aoa.action_machine.intents.entity import entity
from domains.landscape.container_core_entity import ContainerCoreEntity

from .story_map_domain import StoryMapDomain

if TYPE_CHECKING:
    from .user_story_core_entity import UserStoryCoreEntity


class PlanStepStateEntity(BaseStateEntity):
    """A plan step's readiness; for now there are two states: a step is either done or not."""

    sort_order: int = Field(default=0, description="Display order of the states")

    TODO = value(code="todo", display_name="Not done", sort_order=1)
    DONE = value(code="done", display_name="Done", sort_order=2)


class PlanStepLifecycle(Lifecycle[PlanStepStateEntity]):
    """
    The plan step lifecycle: a new step is not done, and a finished one becomes done.

    A new state is added as one line in PlanStepStateEntity and its moves here; the step's
    field stays the same.
    """

    _template = (
        Lifecycle()
        .state(PlanStepStateEntity.TODO)
        .to(PlanStepStateEntity.DONE)
        .initial()
        .state(PlanStepStateEntity.DONE)
        .final()
    )


@entity(
    description="A plan step of a user story: one piece of work in one container",
    domain=StoryMapDomain,
)
class PlanStepCoreEntity(BaseCoreEntity):
    """
    AI-CORE-BEGIN
    ROLE: One piece of work from a story's plan, done in one container.
    CONTRACT: Belongs to exactly one user story and has its place in its plan in order. Points to
        exactly one container; the container, which lives in the landscape plugin, does not know
        its steps. Readiness follows PlanStepLifecycle: for now there are two states, "not done"
        (initial) and "done" (final).
    INVARIANTS: A step on an external container is not our work but a request to the other side.
    AI-CORE-END
    """

    id: str = Field(description="Step id")
    title: str = Field(description="Short title of the step")
    text: str = Field(description="What needs to be done in the container")
    position: int = Field(description="The step's place in the story's plan, counting from the first", ge=0)
    status: PlanStepLifecycle = Field(description="The step's readiness: not done or done")

    user_story: Annotated[
        AssociationOne[UserStoryCoreEntity],
        Inverse(UserStoryCoreEntity, "plan_steps"),
    ] = Field(description="The user story whose plan holds the step")

    container: Annotated[
        AssociationOne[ContainerCoreEntity],
        NoInverse(),
    ] = Field(
        description="The container where the step's work happens; the landscape does not list the steps of a container"
    )

    created_at: datetime = Field(description="When the record was created")
    updated_at: datetime | None = Field(
        default=None, description="When the record last changed; empty if it has not changed yet"
    )
