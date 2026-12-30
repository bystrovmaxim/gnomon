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
    description="The complete Story Map example has one map per boundary, shared across all product views.",
    domain=StoryMapDomain,
)
class StoryMapCoreEntity(BaseCoreEntity):
    """
    AI-CORE-BEGIN
    ROLE: One boundary's map of user stories, shared by every product view.
    CONTRACT: Story Map is optional. A boundary exists independently of all business plugins.
        In the complete example each boundary has one map. Selecting a product filters that map.
    INVARIANTS: Each stage appears under its business function in the same boundary.
        The map owns its ordered release slices.
    AI-CORE-END
    """

    id: str = Field(description="Map id")

    boundary: Annotated[
        AssociationOne[BoundaryCoreEntity],
        NoInverse(),
    ] = Field(description="The boundary shared by all product views of this map")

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
