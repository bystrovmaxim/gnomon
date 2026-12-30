from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Annotated

from pydantic import Field

from aoa.action_machine.domain import (
    AssociationMany,
    AssociationOne,
    BaseCoreEntity,
    BaseStateEntity,
    Inverse,
    Lifecycle,
    NoInverse,
    value,
)
from aoa.action_machine.intents.entity import entity
from domains.organization.boundary_core_entity import BoundaryCoreEntity
from domains.organization.user_core_entity import UserCoreEntity

from .initiative_kind_enum_entity import InitiativeKindEnumEntity
from .story_map_domain import StoryMapDomain

if TYPE_CHECKING:
    from .user_story_core_entity import UserStoryCoreEntity


class InitiativeStateEntity(BaseStateEntity):
    """An initiative's state: draft, approved, done or rejected."""

    sort_order: int = Field(default=0, description="Display order of the states")

    DRAFT = value(code="draft", display_name="Draft", sort_order=1)
    APPROVED = value(code="approved", display_name="Approved", sort_order=2)
    DONE = value(code="done", display_name="Done", sort_order=3)
    REJECTED = value(code="rejected", display_name="Rejected", sort_order=4)


class InitiativeLifecycle(Lifecycle[InitiativeStateEntity]):
    """
    The simplified initiative lifecycle. A draft is discussed and either approved or rejected.
    An approved initiative is carried out through its stories and finished, and it can still be
    dropped after approval.
    """

    _template = (
        Lifecycle()
        .state(InitiativeStateEntity.DRAFT)
        .to(InitiativeStateEntity.APPROVED, InitiativeStateEntity.REJECTED)
        .initial()
        .state(InitiativeStateEntity.APPROVED)
        .to(InitiativeStateEntity.DONE, InitiativeStateEntity.REJECTED)
        .intermediate()
        .state(InitiativeStateEntity.DONE)
        .final()
        .state(InitiativeStateEntity.REJECTED)
        .final()
    )


@entity(
    description="A boundary's initiative: why the stories under it are done",
    domain=StoryMapDomain,
)
class InitiativeCoreEntity(BaseCoreEntity):
    """
    AI-CORE-BEGIN
    ROLE: The answer to "why" for a group of user stories; for now the only kind is PR/FAQ.
    CONTRACT: Belongs to exactly one boundary. It has zero or more stories, and every story lies
        under at most one initiative. It has exactly one author — the user who created it. The state
        follows InitiativeLifecycle: draft, approved, done or rejected.
    INVARIANTS: The initiative's content is not modelled yet: it will be a set of nodes, not a
        document, and will be designed separately. The author never changes and stays the author
        even if blocked.
    AI-CORE-END
    """

    id: str = Field(description="Initiative id")
    name: str = Field(description="Initiative name")
    kind: Annotated[AssociationOne[InitiativeKindEnumEntity], NoInverse()] = Field(
        description="The initiative's kind; only PR/FAQ for now",
    )
    status: InitiativeLifecycle = Field(description="The initiative's state: draft, approved, done or rejected")

    boundary: Annotated[
        AssociationOne[BoundaryCoreEntity],
        NoInverse(),
    ] = Field(description="The boundary the initiative belongs to; the core does not list its initiatives")

    user_stories: Annotated[
        AssociationMany[UserStoryCoreEntity],
        Inverse(UserStoryCoreEntity, "initiative"),
    ] = Field(description="The stories done for this initiative")

    author: Annotated[
        AssociationOne[UserCoreEntity],
        NoInverse(),
    ] = Field(description="The user who created the initiative")

    created_at: datetime = Field(description="When the record was created")
    updated_at: datetime | None = Field(
        default=None, description="When the record last changed; empty if it has not changed yet"
    )
