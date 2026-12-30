from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Annotated

from pydantic import Field

from aoa.action_machine.domain import AssociationOne, BaseCoreEntity, CompositeMany, Inverse, NoInverse
from aoa.action_machine.intents.entity import entity
from domains.organization.boundary_core_entity import BoundaryCoreEntity

from .story_map_domain import StoryMapDomain

if TYPE_CHECKING:
    from .release_slice_core_entity import ReleaseSliceCoreEntity


@entity(
    description="The development map of the whole boundary: user stories under the boundary's backbone",
    domain=StoryMapDomain,
)
class StoryMapCoreEntity(BaseCoreEntity):
    """
    AI-CORE-BEGIN
    ROLE: The only user story map of one boundary.
    CONTRACT: Belongs to exactly one boundary; a boundary has exactly one map. The boundary does
        not know its map: the story map plugin depends on the core, not the other way round.
    INVARIANTS: The map displays its stages under the business areas of its boundary.
        The map owns its release slices.
    AI-CORE-END
    """

    id: str = Field(description="Map id")

    boundary: Annotated[
        AssociationOne[BoundaryCoreEntity],
        NoInverse(),
    ] = Field(description="The boundary the map belongs to; the core does not list its map")

    release_slices: Annotated[
        CompositeMany[ReleaseSliceCoreEntity],
        Inverse(ReleaseSliceCoreEntity, "story_map"),
    ] = Field(
        description="Horizontal slices below the backbone, from top to bottom: what goes into which portion of value"
    )

    created_at: datetime = Field(description="When the record was created")
    updated_at: datetime | None = Field(
        default=None, description="When the record last changed; empty if it has not changed yet"
    )
