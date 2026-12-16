"""Accept only scoped typed facts from a release verified by the service issuer."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from importlib.metadata import version
from typing import Any, Literal, cast
from uuid import UUID

from maxitor.core.errors import CoreRefusalError, LimitReachedError, SignInRefusedError
from maxitor.core.extension_api.events import InspectParams, IntakeParams, IntakeResult
from maxitor.core.extensions.event_intake import INTAKE, EventIntakeController, IntakeUnavailableError
from maxitor.core.extensions.event_read_scope import approved_reads
from maxitor.core.extensions.read_routing_action import ReadRoutingAction, RoutingParams
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugins_storage import PLUGINS_CONNECTION_KEY, PluginsStorage
from maxitor.core.roles import EventWriterRole
from maxitor_plugin_sdk.events.event_record import public_fields
from maxitor_plugin_sdk.events.projection import Document, canonical
from pydantic import UUID7, AwareDatetime, BaseModel, ConfigDict, Field, TypeAdapter

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.context.ctx_constants import Ctx
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class SubmitParams(BaseParams):
    records: list[dict[str, Any]] = Field(min_length=1, description="Ordered facts with no writer or recipient override")


class SubmitResult(BaseResult):
    results: list[dict[str, str]] = Field(description="One durable decision per submitted id in order")


class _Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    id: UUID7
    organization_id: UUID
    written_at: AwareDatetime
    event: str = Field(pattern=r"^[A-Za-z_][A-Za-z0-9_]*$", max_length=200)
    channel: Literal["debug", "business", "security", "compliance", "error"]
    level: Literal["info", "warning", "critical"]
    metadata_only: Literal[True] | None = None
    fields: Document | None = None

    @classmethod
    def read(cls, row: Document) -> "_Record":
        if not isinstance(row.get("written_at"), str) or len(canonical(row)) > 1024 * 1024:
            raise ValueError("invalid event")
        return cls.model_validate(row)


@meta(description="Submit verified organization events to the selected PostgreSQL queue", domain=PluginsDomain)
@check_roles(EventWriterRole)
@depends(ReadRoutingAction, mode=UseCase.extend, description="Read approved event contracts under the shared guard")
@connection(EventIntakeController, key=INTAKE, description="Selected event intake")
@connection(PluginsStorage, key=PLUGINS_CONNECTION_KEY, description="Installed writers and their reviewed declarations")
class SubmitEventsAction(BaseAction[SubmitParams, SubmitResult]):
    """Only the authenticated context selects a writer. A missing commit is retryable."""

    @result_instance("writer", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("release", str, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Verify the live release and the credential behind its service token")
    @context_requires(Ctx.User.user_id, "user.release", "user.process", "user.credential_tag")
    async def writer_aspect(
        self, params: SubmitParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView,
    ) -> dict[str, Any]:
        _ = params, state, box
        intake = cast(EventIntakeController, connections[INTAKE])
        store = cast(PluginsStorage, connections[PLUGINS_CONNECTION_KEY])
        writer, release = str(ctx.get(Ctx.User.user_id)), str(ctx.get("user.release"))
        process, tag = ctx.get("user.process"), ctx.get("user.credential_tag")
        intake.require_live()
        if writer == "core":
            digest = intake.process_digest(process)
            if process != "web":
                verifier = await store.event_process_key(process)
                if not verifier or verifier.revoked_at is not None or verifier.key_hash != digest:
                    raise SignInRefusedError("unauthorized")
            if not digest or release != version("maxitor") or hashlib.sha256(digest.encode()).hexdigest() != tag:
                raise SignInRefusedError("unauthorized")
        else:
            source = await store.event_writer(None, release)
            if process != "plugin" or source is None or source.plugin.entity is None:
                raise SignInRefusedError("unauthorized")
            if (source.plugin.entity.passport_id != writer or not source.service_key_hash
                    or hashlib.sha256(source.service_key_hash.encode()).hexdigest() != tag):
                raise SignInRefusedError("unauthorized")
        return {"writer": writer, "release": release}

    @result_instance("writer", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("release", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("ids", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("saved", dict, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Require a bounded batch with a usable id for every independent decision")
    async def framing_aspect(
        self, params: SubmitParams, state: BaseState, box: ToolsBox, connections: Connections,
    ) -> dict[str, Any]:
        _ = box, connections
        if len(params.records) > 100:
            raise LimitReachedError("batch_too_large")
        adapter = TypeAdapter(UUID7)
        try:
            ids = [adapter.validate_python(row["id"]) for row in params.records]
        except (KeyError, ValueError, TypeError):
            raise CoreRefusalError("invalid_batch") from None
        intake = cast(EventIntakeController, connections[INTAKE])
        review = await intake.inspect(InspectParams(writer=str(state["writer"]), release=str(state["release"]), ids=tuple(ids)))
        if review.limited:
            raise LimitReachedError("event_limit")
        return {**state.to_dict(), "ids": ids, "saved": {row.id: row for row in review.receipts}}

    @result_instance("writer", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("release", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("ids", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("checks", list, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Check each organization, enabled release, catalog entry and offered pair")
    async def permissions_aspect(
        self, params: SubmitParams, state: BaseState, box: ToolsBox, connections: Connections,
    ) -> dict[str, Any]:
        _ = box
        store = cast(PluginsStorage, connections[PLUGINS_CONNECTION_KEY])
        intake = cast(EventIntakeController, connections[INTAKE])
        checks: list[Document] = []
        release = cast(str, state["release"])
        latest = datetime.now(UTC) + timedelta(seconds=60)
        saved = cast(dict[UUID, IntakeResult], state["saved"])
        for key, row in zip(cast(list[UUID], state["ids"]), params.records, strict=True):
            if key in saved:
                checks.append({"saved": saved[key]})
                continue
            try:
                record = _Record.read(row)
            except (TypeError, ValueError, RecursionError):
                checks.append({"reason": "invalid_record"})
                continue
            organization = str(record.organization_id)
            if record.written_at > latest:
                checks.append({"reason": "invalid_timestamp"})
            elif await store.event_organization(organization) is None:
                checks.append({"reason": "unknown_organization"})
            elif state["writer"] == "core":
                item = intake.core_event(record.event)
                if item:
                    pair = {"channel": record.channel, "level": record.level}
                    checks.append({"payload": item["payload"], "offered": pair in item["pairs"]})
                else:
                    checks.append({"reason": "undeclared_event"})
            elif await store.enabled_event_writer(organization, release) is None:
                checks.append({"reason": "writer_disabled"})
            else:
                declaration = await store.event_declaration(release, record.event, record.channel, record.level)
                if declaration:
                    checks.append({"payload": json.loads(declaration.payload_schema), "offered": bool(len(declaration.offers))})
                else:
                    checks.append({"reason": "undeclared_event"})
        return {"writer": state["writer"], "release": release, "ids": state["ids"], "checks": checks}

    @result_instance("decisions", list, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Keep only sanitized public fields or the exact metadata envelope")
    async def publication_aspect(
        self, params: SubmitParams, state: BaseState, box: ToolsBox, connections: Connections,
    ) -> dict[str, Any]:
        _ = box, connections
        decisions = []
        ids = cast(list[UUID], state["ids"])
        checks = cast(list[Document], state["checks"])
        for key, raw, check in zip(ids, params.records, checks, strict=True):
            if "saved" in check:
                decisions.append(check)
                continue
            reason = check.get("reason")
            safe = None
            if reason is None:
                try:
                    if check["offered"]:
                        fields = raw.get("fields")
                        if "metadata_only" in raw or not isinstance(fields, dict):
                            raise ValueError("public fields required")
                        if state["writer"] == "core" and fields.get("organization_id") != raw["organization_id"]:
                            raise ValueError("inconsistent organization")
                        raw = {**raw, "fields": public_fields(check["payload"], fields)}
                    elif "fields" in raw or raw.get("metadata_only") is not True:
                        raise ValueError("metadata required")
                    safe = canonical(raw).decode()
                except (TypeError, ValueError, RecursionError):
                    reason = "invalid_payload"
            decisions.append({"id": key, "writer": state["writer"], "release": state["release"], "record": safe, "reason": reason})
        return {"decisions": decisions}

    @summary_aspect("Wait for durable decisions in submission order")
    async def submit_summary(
        self, params: SubmitParams, state: BaseState, box: ToolsBox, connections: Connections,
    ) -> SubmitResult:
        _ = params
        intake = cast(EventIntakeController, connections[INTAKE])
        store = cast(PluginsStorage, connections[PLUGINS_CONNECTION_KEY])
        results = []
        for decision in cast(list[Document], state["decisions"]):
            if "saved" in decision:
                outcome = cast(IntakeResult, decision["saved"])
            elif decision["record"] is None or intake.reads is None:
                outcome = await intake.submit(IntakeParams.model_validate(decision))
            else:
                row = json.loads(decision["record"])
                org = UUID(row["organization_id"])
                try:
                    async with store.event_period(str(org)):
                        with approved_reads(store, org, decision["writer"], decision["release"]):
                            snapshot = await box.run(ReadRoutingAction, RoutingParams(
                                organization=org, writer=decision["writer"], release=decision["release"],
                                event=row["event"], channel=row["channel"], level=row["level"],
                            ), {INTAKE: intake})
                            outcome = await intake.submit(IntakeParams.model_validate({**decision, "routing": snapshot.routing}))
                except Exception:
                    raise IntakeUnavailableError("events_unavailable") from None
            if outcome.reason:
                results.append({"id": str(outcome.id), "status": "refused", "reason": outcome.reason})
            else:
                results.append({"id": str(outcome.id), "status": "accepted"})
        return SubmitResult(results=results)
