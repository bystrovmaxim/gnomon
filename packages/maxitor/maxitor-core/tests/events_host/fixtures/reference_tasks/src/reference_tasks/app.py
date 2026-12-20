"""The same private card backend is packaged with each fixture's own passport and schema."""

import os
from contextlib import asynccontextmanager

from fastapi.responses import JSONResponse
from maxitor_plugin_sdk import references as ref
from maxitor_plugin_sdk.roles import CORE_ROLES
from pydantic import ValidationError

from aoa.action_machine.auth.jwt_auth.jwt_auth_coordinator import JwtAuthCoordinator
from aoa.action_machine.exceptions.access_denied import AccessDenied
from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator
from aoa.action_machine.resources.per_call_connection import PerCallConnection
from aoa.action_machine.resources.postgres import PostgresPool
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine
from aoa.fastapi import FastApiAdapter

from .add_card_action import AddCardAction
from .card_access_action import CardAccessAction
from .card_auth_coordinator import CardAuthCoordinator
from .card_storage import CardStorage
from .card_target_action import CardTargetAction
from .choice_gateway import ChoiceGateway
from .edit_card_action import EditCardAction
from .fixture_transport import FixtureTransport
from .follow_contract_action import FollowContractAction
from .list_cards_action import ListCardsAction
from .passport import DECLARED, PASSPORT, PREFIX, SOURCE_TYPE
from .selection_action import SelectionAction
from .write_card_action import WriteCardAction


def create_app(dsn=None, jwks_url=None, *, machine=None, gateway_origin=None, service_key=None, transport=None, recovery=True):
    address = dsn or os.environ["MAXITOR_PLUGIN_DSN"]
    keys = jwks_url or os.environ["MAXITOR_CORE_JWKS_URL"]
    origin = gateway_origin or os.environ.get("MAXITOR_GATEWAY_URL", "https://unconfigured.invalid")
    secret = service_key or os.environ.get("MAXITOR_PLUGIN_SERVICE_KEY", "")
    runtime = machine or ActionProductMachine(graph_coordinator=create_node_graph_coordinator())
    pools = {}

    def open_storage():
        return CardStorage(pool=pools["cards"])

    async def close_storage(store):
        await store.close()

    if transport is None and SOURCE_TYPE == "task":
        transport = FixtureTransport()
    storage = PerCallConnection(factory=open_storage, finalize=close_storage)
    gateway = ref.ReferenceGateway(origin, PASSPORT["id"], service_key=secret, transport=transport)
    choices = ChoiceGateway(origin, secret, transport)
    bindings = ref.ReferenceBindings(
        passport=PASSPORT, storage=storage, storage_type=CardStorage, gateway=gateway, machine=runtime,
        access={SOURCE_TYPE: CardAccessAction}, writes={SOURCE_TYPE: WriteCardAction},
    )

    @asynccontextmanager
    async def lifespan(_app):
        async with PostgresPool(address, min_size=1, max_size=8) as pool:
            pools["cards"] = pool
            if recovery:
                async with bindings.lifespan():
                    yield
            else:
                yield

    tokens = JwtAuthCoordinator(
        jwks_url=keys, algorithm="EdDSA", audience=PASSPORT["id"], issuer="maxitor",
        role_registry=CORE_ROLES, session_id_claim="sid",
    )
    adapter = FastApiAdapter(machine=runtime, auth_coordinator=CardAuthCoordinator(tokens), title=PASSPORT["title"], version=PASSPORT["version"])
    local = {ref.CONSUMER: storage, ref.REFERENCE_GATEWAY: gateway}
    adapter.get(PREFIX + "/follow-contract", FollowContractAction)
    adapter.get(PREFIX + "/items", ListCardsAction, connections=local | {"choices": choices})
    adapter.post(PREFIX + "/items", AddCardAction, connections=local)
    adapter.patch(PREFIX + "/items", EditCardAction, connections=local)
    adapter.get(PREFIX + "/selection", SelectionAction, connections={ref.REFERENCE_GATEWAY: gateway, "choices": choices})
    for route, action in (
        ("attach", ref.AttachReferenceAction), ("replace", ref.ReplaceReferenceAction),
        ("detach", ref.DetachReferenceAction), ("remove", ref.RemoveReferenceSourceAction),
        ("open", ref.OpenSavedReferenceAction),
    ):
        adapter.post(PREFIX + "/references/" + route, action, connections=bindings.connections)
    ref.register_reference_routes(
        adapter, passport=PASSPORT, storage=storage, consumer=bindings,
        auth=ref.ReferenceAuthCoordinator.for_plugin(PASSPORT["id"], keys),
        targets={name: CardTargetAction for name in DECLARED.targets}, panels=("/items",) if DECLARED.targets else (),
    )
    app = adapter.build(lifespan=lifespan)
    app.state.action_adapter = adapter
    app.state.references = bindings
    app.add_exception_handler(ref.ReferenceRefusalError, ref.reference_refusal)

    @app.exception_handler(AccessDenied)
    async def denied(_request, _error):
        return JSONResponse({"error": "not_found"}, status_code=404)

    @app.exception_handler(ValidationError)
    async def malformed(_request, _error):
        return JSONResponse({"error": "invalid"}, status_code=422)

    return app
