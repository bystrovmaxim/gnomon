"""The operator can only ask the original consumer to re-deliver its own durable outcome."""

import json
from datetime import UTC, datetime
from uuid import UUID, uuid4

import httpx
import pytest
from maxitor_plugin_sdk.references.actions.recover_reference_step_action import (
    RecoverReferenceStepAction,
    RecoverReferenceStepParams,
)
from maxitor_plugin_sdk.references.actions.repair_reference_action import RepairReferenceAction, RepairReferenceParams
from maxitor_plugin_sdk.references.reference_bindings_controller import BINDINGS
from maxitor_plugin_sdk.references.reference_operator_request import ReferenceOperatorRequest
from maxitor_plugin_sdk.references.reference_refusal_error import ReferenceRefusalError
from maxitor_plugin_sdk.references.reference_repair_proof import ReferenceRepairProof
from maxitor_plugin_sdk.references.reference_user import ReferenceUser
from maxitor_plugin_sdk.references.storage.reference_consumer_storage import CONSUMER
from maxitor_plugin_sdk.references.storage.reference_gateway import REFERENCE_GATEWAY, ReferenceGateway
from maxitor_plugin_sdk.references.storage.reference_owner_storage import OWNER
from maxitor_plugin_sdk.references.verified_reference_scope import VerifiedReferenceScope
from maxitor_plugin_sdk.roles import AdministratorRole, ServiceRole

from aoa.action_machine.context import Context
from tests.reference_consumer_fixture import contract as contract
from tests.reference_consumer_fixture import reference_database as reference_database
from tests.test_handled_events import dsn as dsn


@pytest.mark.asyncio
async def test_repair_consumes_fresh_evidence_without_replaying_a_business_write(contract):
    owner = contract.owner
    operation = UUID(int=1)
    contract.offline.add("cancel")
    with pytest.raises(ReferenceRefusalError):
        await contract.run(contract.params(operation_id=operation))
    for _ in range(6):
        await contract.due()
    generation = await contract.db.fetchval(
        "SELECT subject_reference_attachment_id FROM reference_operations WHERE organization_id=$1 AND id=$2",
        owner.org, operation,
    )
    assert generation and (generation, contract.target.lifetime) in await contract.holds()
    now = datetime.now(UTC)
    pair = dict(
        organization_id=owner.org, owner_organization_plugin_id=owner.owner, owner_release_id=owner.release, owner_period=now,
        consumer_organization_plugin_id=owner.consumer, consumer_release_id=uuid4(), consumer_period=now, request_digest="0"*64,
    )

    async def backend(request):
        if not request.url.path.endswith("/repair"):
            return await contract.dispatch(request)
        assert request.headers["authorization"] == "Bearer service"
        assert not consumer_store._conn.is_in_transaction()
        proof = ReferenceRepairProof.model_validate(json.loads(request.content))
        ctx = Context(user=ReferenceUser(
            organization="atlas", user_id="plugin:tasks", roles=(ServiceRole,), installation=owner.authority,
            reference_scope=VerifiedReferenceScope(**pair, purpose="repair", user_id=None), reference_input=proof,
        ))
        store = owner.session()
        await store.open()
        try:
            receipt = await owner.machine.run(
                ctx, RepairReferenceAction(), RepairReferenceParams.model_validate(proof.model_dump()),
                {OWNER: store, BINDINGS: owner.bindings},
            )
        finally:
            await store.close()
        return httpx.Response(200, json=receipt.model_dump(mode="json"))

    gateway = ReferenceGateway("https://gateway.test", "test", service_key=contract.service_key, transport=httpx.MockTransport(backend))
    for action, expected in (("evidence", "cancelled"), ("reschedule", "scheduled"), ("redeliver", "repaired")):
        data = dict(
            action=action, owner_organization_plugin_id=owner.owner, consumer_organization_plugin_id=owner.consumer,
            operation_id=operation, generation=generation,
        )
        if action == "redeliver":
            data.update(ticket="a"*64, actor_id=owner.member, attempt_id=uuid4(), reason="Interrupted", expires=int(now.timestamp())+60)
        ctx = Context(user=ReferenceUser(
            organization="atlas", user_id=str(owner.member), roles=(AdministratorRole,), installation=contract.authority,
            reference_scope=VerifiedReferenceScope(**pair, purpose=action, user_id=owner.member),
            reference_input=ReferenceOperatorRequest.model_validate(data),
        ))
        consumer_store = contract.session()
        await consumer_store.open()
        try:
            reply = await owner.machine.run(
                ctx, RecoverReferenceStepAction(), RecoverReferenceStepParams.model_validate(data),
                {CONSUMER: consumer_store, REFERENCE_GATEWAY: gateway},
            )
            assert reply.outcome == expected
        finally:
            await consumer_store.close()
    assert not await contract.holds()
    assert not await contract.current()
