from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Annotated

from pydantic import Field

from aoa.action_machine.domain import AssociationMany, AssociationOne, BaseCoreEntity, CompositeMany, Inverse, NoInverse
from aoa.action_machine.intents.entity import entity
from domains.organization.boundary_core_entity import BoundaryCoreEntity
from domains.organization.user_core_entity import UserCoreEntity

from .landscape_domain import LandscapeDomain

if TYPE_CHECKING:
    from .interface_core_entity import InterfaceCoreEntity
    from .software_system_core_entity import SoftwareSystemCoreEntity


@entity(
    description="A service, app, database or queue owned by one software system. Other containers can use its published interfaces.",
    domain=LandscapeDomain,
)
class ContainerCoreEntity(BaseCoreEntity):
    """
    AI-CORE-BEGIN
    ROLE: A running unit inside a product or the single entry point to an external system.
    CONTRACT: Its system determines its business roles. Transfer an internal container to another
        product in this boundary in one operation. Keep its identity, interfaces, bindings and
        history and each product's business relationships. Check plan steps, interface consumers
        and other protected references before deleting it. An external entry stays with its system.
    INVARIANTS: The three destinations are optional for either kind. Omit credentials, including
        fragment keys. Changing a binding preserves prior revisions, the other destinations and
        any other container using the same file. On project removal or replacement clear both
        repository details first. Apply only details explicitly supplied for the new project.
    AI-CORE-END
    """

    id: str = Field(description="Container id")
    name: str = Field(description="Container name, for example the residents' mobile app or a bank's API")
    description: str = Field(description="What the container does")
    kind: str = Field(description="Container kind: service, database, mobile app, web app, queue")
    repository_url: str | None = Field(
        default=None,
        description="GitHub or GitLab project. Recording it alone is valid. History requires a resolved project, branch and file.",
    )
    repository_branch: str | None = Field(
        default=None, description="Branch of this repository. Clear it when removing or replacing the project."
    )
    repository_graph_path: str | None = Field(
        default=None, description="Repository-relative graph file. Clear it when removing or replacing the project."
    )
    graph_url: str | None = Field(
        default=None,
        description="Independent graph file or live graph endpoint. Its version can differ from the repository.",
    )
    service_url: str | None = Field(
        default=None, description="Address that opens the running service. It supplies no graph or history."
    )

    boundary: Annotated[
        AssociationOne[BoundaryCoreEntity],
        NoInverse(),
    ] = Field(description="The same boundary as the owning system")

    software_system: Annotated[
        AssociationOne[SoftwareSystemCoreEntity],
        Inverse(SoftwareSystemCoreEntity, "containers"),
    ] = Field(description="The one system that owns this container, regardless of who uses its interfaces")

    published_interfaces: Annotated[
        CompositeMany[InterfaceCoreEntity],
        Inverse(InterfaceCoreEntity, "publisher"),
    ] = Field(description="The interfaces the container publishes for others; there may be many")

    used_interfaces: Annotated[
        AssociationMany[InterfaceCoreEntity],
        Inverse(InterfaceCoreEntity, "consumers"),
    ] = Field(description="Interfaces this container consumes from other containers in the same boundary")

    owner: Annotated[
        AssociationOne[UserCoreEntity] | None,
        NoInverse(),
    ] = Field(
        default=None,
        description="Optional person responsible for an internal container. External entry points have no personal owner.",
    )

    created_at: datetime = Field(description="When the record was created")
    updated_at: datetime | None = Field(
        default=None, description="When the record last changed; empty if it has not changed yet"
    )
