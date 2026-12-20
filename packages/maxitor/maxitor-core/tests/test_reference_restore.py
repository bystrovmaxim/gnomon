"""Keep restore holds within a single organization and one hop of the restored installation."""

from dataclasses import replace
from uuid import UUID, uuid4

import pytest
from maxitor.core.plugins.actions.select_restore_participants_action import (
    SelectRestoreParticipantsAction,
    SelectRestoreParticipantsParams,
)
from maxitor_plugin_sdk.events.machine import EventMachine
from maxitor_plugin_sdk.references import ReferenceDeclarations

from tests.test_reference_lifecycle import CONSUMER, INSTALLER, ORG, OWNER


async def participants(subject, *selections):
    return await EventMachine().machine.run(
        INSTALLER, SelectRestoreParticipantsAction(),
        SelectRestoreParticipantsParams(organization=UUID(ORG), installation=UUID(subject.installation), selections=selections),
        {},
    )


@pytest.mark.parametrize("subject", [OWNER, CONSUMER], ids=["owner", "consumer"])
async def test_restore_participants_include_the_disabled_peer_in_stable_order(subject):
    result = await participants(subject, replace(CONSUMER, state="disabled"), replace(OWNER, state="disabled"))
    assert list(result.roles) == sorted([OWNER.installation, CONSUMER.installation])
    assert result.roles == {OWNER.installation: ("owner",), CONSUMER.installation: ("consumer",)}


async def test_restore_stops_at_direct_peers_and_keeps_each_role():
    middle = replace(CONSUMER, references=replace(CONSUMER.references, targets=("card",)))
    second_hop = replace(
        CONSUMER, installation=str(uuid4()), passport_id="test.schedule",
        references=replace(CONSUMER.references, uses=(
            replace(CONSUMER.references.uses[0], owner=middle.passport_id, target="card"),
        )),
    )
    result = await participants(OWNER, second_hop, middle, OWNER)
    assert result.roles == {OWNER.installation: ("owner",), middle.installation: ("owner", "consumer")}


@pytest.mark.parametrize("peer", [OWNER, replace(CONSUMER, organization=str(uuid4()))], ids=["duplicate", "foreign"])
async def test_restore_rejects_an_ambiguous_selection(peer):
    with pytest.raises(ValueError, match="ambiguous reference selection"):
        await participants(OWNER, OWNER, peer)


@pytest.mark.parametrize("rows", [(CONSUMER,), (replace(OWNER, references=ReferenceDeclarations()),)])
async def test_restore_requires_the_selected_reference_release(rows):
    with pytest.raises(ValueError, match="missing reference selection"):
        await participants(OWNER, *rows)
