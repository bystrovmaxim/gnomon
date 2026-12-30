from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Annotated

from pydantic import Field

from aoa.action_machine.domain import AssociationMany, AssociationOne, BaseCoreEntity, Inverse
from aoa.action_machine.intents.entity import entity

from .landscape_domain import LandscapeDomain

if TYPE_CHECKING:
    from .container_core_entity import ContainerCoreEntity


@entity(
    description="A set of related endpoints of a container on one protocol, for example a mobile API over HTTP",
    domain=LandscapeDomain,
)
class InterfaceCoreEntity(BaseCoreEntity):
    """
    AI-CORE-BEGIN
    ROLE: What links one container to another: a set of related endpoints on one protocol.
    CONTRACT: Exactly one container publishes this interface. Other containers in the same boundary
        can consume it. A different protocol identifies a separate interface.
    INVARIANTS: Trace a dependency from each consumer's system to the publisher's system.
        Interface use leaves ownership and business roles unchanged.
    AI-CORE-END
    """

    id: str = Field(description="Interface id")
    name: str = Field(description="Interface name, for example admin, mobile or payment")
    description: str = Field(description="Who the interface is for and what is done through it")
    protocol: str = Field(description="The interface's protocol, for example http, mcp, grpc, sftp")

    publisher: Annotated[
        AssociationOne[ContainerCoreEntity],
        Inverse(ContainerCoreEntity, "published_interfaces"),
    ] = Field(description="The one container that publishes and owns this interface")

    consumers: Annotated[
        AssociationMany[ContainerCoreEntity],
        Inverse(ContainerCoreEntity, "used_interfaces"),
    ] = Field(
        description="Other containers in the same boundary that use this interface without acquiring its publisher"
    )

    created_at: datetime = Field(description="When the record was created")
    updated_at: datetime | None = Field(
        default=None, description="When the record last changed; empty if it has not changed yet"
    )
