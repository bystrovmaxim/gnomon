"""The ordinary AOA log is independent from the durable organization writer."""

from datetime import UTC, datetime
from uuid import RFC_4122, UUID

import pytest
from maxitor_plugin_sdk.events.event_record import organization_scope, record
from maxitor_plugin_sdk.events.identity import identity
from maxitor_plugin_sdk.events.machine import EventMachine
from maxitor_plugin_sdk.events.maxitor_event_logger import MaxitorEventLogger
from maxitor_plugin_sdk.roles import MemberRole

from aoa.action_machine.context.context import Context
from aoa.action_machine.context.user_info import UserInfo
from aoa.action_machine.domain import BaseDomain
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.emits import emits
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.logging import Channel, Level
from aoa.action_machine.logging.base_logger import BaseLogger
from aoa.action_machine.logging.log_var_payloads import LogChannelPayload, LogLevelPayload
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.model.base_event import BaseEvent
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox

ATLAS = "11111111-1111-4111-8111-111111111111"


class SavedEvent(BaseEvent):
    title: str


class ReversedEvent(BaseEvent):
    reason: str


class InvitationAcceptedEvent(BaseEvent):
    organization_id: str


class SignInEvent(BaseEvent):
    login: str


class UnsafeEvent(BaseEvent):
    details: list[dict[str, str]]


class RecordingDomain(BaseDomain):
    name = "recording"
    description = "Recording fixture"
    events = (SavedEvent, ReversedEvent)


class SaveParams(BaseParams):
    password: str


class SaveResult(BaseResult):
    pass


@meta(description="Save a title", domain=RecordingDomain)
@check_roles(MemberRole)
class SaveAction(BaseAction[SaveParams, SaveResult]):
    @summary_aspect("Save and reverse")
    @emits(SavedEvent, ReversedEvent)
    async def save_summary(self, params: SaveParams, state: BaseState, box: ToolsBox, connections: Connections) -> SaveResult:
        await box.info(Channel.business, "Saved", SavedEvent(title="First"))
        await box.warning(Channel.security, "Reversed", ReversedEvent(reason="owner request"))
        return SaveResult()


class OrdinaryLogger(BaseLogger):
    def __init__(self):
        super().__init__()
        self.lines = []

    async def write(self, scope, message, var, ctx, state, params, indent):
        self.lines.append(message)


def contract(*events, producer="acme.writer", offered=True):
    catalog = {}
    for event in events:
        key = producer + ":" + event.__name__
        catalog[key] = {
            "qualified_name": key, "organization": "organization_id" if producer == "core" else "address",
            "payload": event.model_json_schema(mode="serialization"),
            "pairs": [{"channel": "business", "level": "info"}] if offered else [],
        }
    return {"producer": producer, "catalog": catalog, "capture": True}


def typed(event, channel=Channel.business, level=Level.info):
    return event.model_copy(update={"channels": LogChannelPayload(channel, "mask"), "level": LogLevelPayload(level, "level")})


def test_uuid7_clock_ties_keep_random_bits():
    ns = 1_780_000_000_123_456_000
    pairs = [identity(ns) for _ in range(128)]
    assert len(set(pairs)) == len(pairs)
    for key, stamp in pairs:
        parsed = UUID(key)
        assert parsed.int >> 80 == ns // 1_000_000
        assert parsed.variant == RFC_4122 and parsed.version == 7
        assert stamp.endswith("Z") and datetime.fromisoformat(stamp) == datetime.fromtimestamp(ns / 1e9, UTC)


@pytest.mark.asyncio
async def test_one_action_preserves_the_ordinary_sink_and_writes_only_once(tmp_path):
    rows = []

    async def append(row):
        rows.append(row)

    async def run(*extra):
        ordinary = OrdinaryLogger()
        async with EventMachine(sinks=[ordinary, *extra]) as runtime:
            with organization_scope(ATLAS):
                await runtime.machine.run(Context(user=UserInfo(user_id=ATLAS, session_id="s1", roles=(MemberRole,))), SaveAction(), SaveParams(password="secret"), {})
        return ordinary.lines

    before = await run()
    assert not list(tmp_path.iterdir())
    logger = MaxitorEventLogger(contract(SavedEvent, ReversedEvent), append)
    assert await run(logger) == before
    assert [r["event"] for r in rows] == ["SavedEvent", "ReversedEvent"]
    assert rows[0]["fields"] == {"title": "First"}
    assert rows[1]["fields"] == {"reason": "owner request"}
    assert rows[0]["id"] != rows[1]["id"]
    assert "secret" not in str(rows) and "private" not in str(rows)


def test_scope_masks_and_publication():
    saved = SavedEvent(title="write ann@example.com and bob@other.net")
    catalog = contract(SavedEvent)
    assert record(catalog, typed(saved)) is None
    core = contract(InvitationAcceptedEvent, producer="core")
    assert record(core, typed(InvitationAcceptedEvent(organization_id=ATLAS)))["organization_id"] == ATLAS
    assert record(core, typed(SignInEvent(login="user"))) is None
    with organization_scope(ATLAS):
        assert record(catalog, typed(saved, Channel.business | Channel.error)) is None
        assert record(catalog, typed(saved, level=Level.info | Level.warning)) is None
        assert record(catalog, {"event": "SavedEvent"}) is None
        assert record(catalog, typed(SignInEvent(login="user"))) is None
        masked = record(catalog, typed(saved))
        assert "@" not in str(masked) and "write" in masked["fields"]["title"]
        for channel in Channel:
            for level in Level:
                result = record(contract(SavedEvent, offered=False), typed(saved, channel, level))
                assert result["organization_id"] == ATLAS and result["fields"] == masked["fields"]
        for name in ("token", "accessCode", "password", "secret", "body"):
            with pytest.raises(ValueError):
                record(contract(UnsafeEvent), typed(UnsafeEvent(details=[{name: "hidden"}])))
            with pytest.raises(ValueError):
                record(contract(UnsafeEvent, offered=False), typed(UnsafeEvent(details=[{name: "hidden"}])))
    assert record(catalog, typed(saved)) is None


@pytest.mark.asyncio
async def test_failure_is_visible_outside_the_ordinary_sinks(caplog):
    async def failed(_):
        raise OSError("sensitive location")

    logger = MaxitorEventLogger(contract(SavedEvent), failed)
    with organization_scope(ATLAS):
        await logger.write(None, "private", typed(SavedEvent(title="private")), None, None, None, 0)
    assert "write_failed" in caplog.text and "sensitive" not in caplog.text and "private" not in caplog.text
