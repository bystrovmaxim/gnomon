"""A reviewed cancellation or refusal leaves one matching owner receipt, even after a failed response."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from maxitor_plugin_sdk.references.actions.repair_reference_action import RepairReferenceAction, RepairReferenceParams
from maxitor_plugin_sdk.references.reference_bindings_controller import BINDINGS
from maxitor_plugin_sdk.references.reference_repair_proof import ReferenceRepairProof
from maxitor_plugin_sdk.references.reference_user import ReferenceUser
from maxitor_plugin_sdk.references.storage.reference_owner_storage import OWNER, ReferenceOwnerStorage
from maxitor_plugin_sdk.references.verified_reference_scope import VerifiedReferenceScope
from maxitor_plugin_sdk.roles import ServiceRole

from aoa.action_machine.context import Context
from tests.reference_owner_fixture import database as database
from tests.reference_owner_fixture import owner as owner
from tests.test_handled_events import dsn as dsn

pytestmark = pytest.mark.asyncio


@pytest.mark.parametrize("decision", ["missing", "live", "stale", "cancelled", "audit_failure"])
async def test_original_cancellation_and_attempt_are_atomic(owner, decision, monkeypatch):
    if decision != "missing":
        await owner.call("reserve", owner.request)
    if decision == "live":
        await owner.call("confirm", owner.settlement("saved"))
    data = owner.settlement("cancelled").model_dump()
    if decision == "stale":
        data["operation_id"] = data["originating_operation_id"] = uuid4()
    moment = datetime.now(UTC)
    proof = ReferenceRepairProof(
        **data, actor_id=owner.member, attempt_id=uuid4(), reason="Interrupted and cancelled",
        ticket="c" * 64, expires=int(moment.timestamp()) + 60,
    )
    verified = VerifiedReferenceScope(
        purpose="repair", organization_id=owner.org, user_id=None, owner_organization_plugin_id=owner.owner,
        owner_release_id=owner.release, owner_period=moment, consumer_organization_plugin_id=owner.consumer,
        consumer_release_id=uuid4(), consumer_period=moment, request_digest="a" * 64,
    )
    ctx = Context(user=ReferenceUser(
        organization="atlas", user_id="plugin:test.consumer", roles=(ServiceRole,), installation=owner.authority, reference_scope=verified,
        reference_input=proof,
    ))
    resource = owner.session()
    await resource.open()
    try:
        async def send():
            return await owner.machine.run(
                ctx, RepairReferenceAction(), RepairReferenceParams.model_validate(proof.model_dump()),
                {OWNER: resource, BINDINGS: owner.bindings},
            )

        if decision == "audit_failure":
            async def fail_write(*args):
                raise RuntimeError("audit interruption")

            with monkeypatch.context() as fault:
                fault.setattr(ReferenceOwnerStorage, "record_reference_attempt", fail_write)
                with pytest.raises(RuntimeError, match="audit interruption"):
                    await send()
            async with owner.transaction() as check:
                held = await check.reference_protection(owner.org, owner.consumer, proof.generation)
                assert held.state.current_state == "reserved"
                assert not await check.reference_attempt(owner.org, owner.owner, owner.consumer, proof.attempt_id)
        reply = await send()
        assert reply == await send()
        allowed = decision in ("cancelled", "audit_failure")
        assert reply.outcome == ("repaired" if allowed else "refused")
        async with owner.transaction() as check:
            audit = await check.reference_attempt(owner.org, owner.owner, owner.consumer, proof.attempt_id)
            assert audit.created_at == reply.recorded_at
            assert audit.reason == proof.reason
            assert audit.reference_outcome.code == ("cancelled" if allowed else "refused")
            rows = await check.pending_references(owner.org, owner.owner)
            assert len(rows) == (1 if decision == "stale" else 0)
            protection = await check.reference_protection(owner.org, owner.consumer, proof.generation)
            if protection:
                assert protection.state.current_state == ("cancelled" if allowed else "confirmed" if decision == "live" else "reserved")
    finally:
        await resource.close()
