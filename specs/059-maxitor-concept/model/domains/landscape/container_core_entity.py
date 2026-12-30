from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Annotated

from pydantic import Field

from aoa.action_machine.domain import AssociationMany, AssociationOne, BaseCoreEntity, CompositeMany, Inverse, NoInverse
from aoa.action_machine.intents.entity import entity
from domains.backbone.business_area_core_entity import BusinessAreaCoreEntity
from domains.organization.boundary_core_entity import BoundaryCoreEntity
from domains.organization.user_core_entity import UserCoreEntity

from .landscape_domain import LandscapeDomain

if TYPE_CHECKING:
    from .digital_product_spec_entity import DigitalProductSpecEntity
    from .external_system_spec_entity import ExternalSystemSpecEntity
    from .interface_core_entity import InterfaceCoreEntity


@entity(
    description="The C4 level below a Software System: what actually runs — a service, a database, an app, a queue",
    domain=LandscapeDomain,
)
class ContainerCoreEntity(BaseCoreEntity):
    """
    AI-CORE-BEGIN
    ROLE: What actually runs; most often a service, so people call containers services.
    CONTRACT: Belongs to exactly one boundary and is paid for by exactly one business area of its
        backbone. Either ours — working for zero or more digital products — or external — the entry
        point of exactly one external system, belonging to no product. Publishes its interfaces (many)
        and uses those of others (many to many). Created by hand together with a link: ours to the
        graph history on GitHub and, if the service runs, to the live graph; an external one to the
        service's web address. The interfaces and links of our container are derived from its code;
        for an external one they are entered by hand: there is no source code.
    INVARIANTS: Our container without a single product is a signal that it serves no value. A container
        is the highest level with real links; links between Software Systems are derived from container
        links. The history link holds no access keys: only a public link to the graph file. Graph links
        exist only on our container, the service's web address only on an external one. An external
        container has a business area too: the one that answers for the integration with that partner.
        The container does not know the plan steps done in it: they live in the story map plugin and
        point at the container one way.
    AI-CORE-END
    """

    id: str = Field(description="Container id")
    name: str = Field(description="Container name, for example the residents' mobile app or a bank's API")
    description: str = Field(description="What the container does")
    kind: str = Field(description="Container kind: service, database, mobile app, web app, queue")
    live_graph_url: str | None = Field(
        default=None,
        description="Address of the running container's live graph: the service or its graph-json; empty if there is none",
    )
    graph_history_url: str | None = Field(
        default=None,
        description="Link to the container's graph file on GitHub, through which Maxitor opens its version history; no keys",
    )
    service_url: str | None = Field(
        default=None,
        description="Web address of an external service, for example its website or API documentation; only on an external container",
    )

    boundary: Annotated[
        AssociationOne[BoundaryCoreEntity],
        NoInverse(),
    ] = Field(description="The boundary the container is recorded in; the core does not list its containers")

    business_area: Annotated[
        AssociationOne[BusinessAreaCoreEntity],
        NoInverse(),
    ] = Field(
        description="The business area that pays for the container; for an external one — the area that answers for the integration"
    )

    digital_products: Annotated[
        AssociationMany[DigitalProductSpecEntity],
        Inverse(DigitalProductSpecEntity, "containers"),
    ] = Field(description="The digital products our container works for; an external container has none")

    external_system: Annotated[
        AssociationOne[ExternalSystemSpecEntity] | None,
        Inverse(ExternalSystemSpecEntity, "container"),
    ] = Field(
        default=None,
        description="The external system this container is the entry point of; our container has none",
    )

    published_interfaces: Annotated[
        CompositeMany[InterfaceCoreEntity],
        Inverse(InterfaceCoreEntity, "publisher"),
    ] = Field(description="The interfaces the container publishes for others; there may be many")

    used_interfaces: Annotated[
        AssociationMany[InterfaceCoreEntity],
        Inverse(InterfaceCoreEntity, "consumers"),
    ] = Field(description="Other containers' interfaces this container uses; this is how a container link arises")

    owner: Annotated[
        AssociationOne[UserCoreEntity] | None,
        NoInverse(),
    ] = Field(default=None, description="The user who owns our container; an external container has no owner")

    created_at: datetime = Field(description="When the record was created")
    updated_at: datetime | None = Field(
        default=None, description="When the record last changed; empty if it has not changed yet"
    )
