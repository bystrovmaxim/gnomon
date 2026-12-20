"""Initialize the host-owned writer verifiers and drain earlier committed submissions."""

import json
from datetime import UTC, datetime
from typing import cast
from uuid import UUID, uuid4

from maxitor.core.datamodel.platform.event_service_key import EventServiceKeyCoreEntity
from maxitor.core.extension_api.events import InspectParams
from maxitor.core.extensions.event_intake import INTAKE, EventIntakeController
from maxitor.core.extensions.event_read_scope import approved_reads
from maxitor.core.extensions.read_routing_action import ReadRoutingAction, RoutingParams
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugins_storage import PLUGINS_CONNECTION_KEY, PluginsStorage
from maxitor.core.roles import EventWriterRole
from pydantic import Field

from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class PrepareParams(BaseParams):
    """The application supplies only its own registered resources."""


class PrepareResult(BaseResult):
    recovered: int = Field(description="Staged submissions finalized before readiness")


@meta(description="Prepare writer verifiers and recover committed event records", domain=PluginsDomain)
@check_roles(EventWriterRole)
@depends(
    ReadRoutingAction, mode=UseCase.extend, description="Recover an existing accepted record through current grants"
)
@connection(EventIntakeController, key=INTAKE, description="Selected events binding")
@connection(PluginsStorage, key=PLUGINS_CONNECTION_KEY, description="Core verifiers and registered contracts")
class PrepareEventsAction(BaseAction[PrepareParams, PrepareResult]):
    @result_instance("ready", bool, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Register distinct non-web process verifiers and preserve revocation across restarts")
    async def keys_aspect(
        self,
        params: PrepareParams,
        state: BaseState,
        box: ToolsBox,
        connections: Connections,
    ) -> dict[str, bool]:
        _ = params, state, box
        intake = cast(EventIntakeController, connections[INTAKE])
        store = cast(PluginsStorage, connections[PLUGINS_CONNECTION_KEY])
        now = datetime.now(UTC)
        await store.begin()
        try:
            for process in ("installer", "runner", "worker"):
                digest = intake.process_digest(process)
                if digest:
                    if await store.event_writer(digest) is not None:
                        raise ValueError("reused service verifier")
                    await store.save_event_key(
                        EventServiceKeyCoreEntity(
                            id=uuid4(),
                            process_name=process,
                            key_hash=digest,
                            revoked_at=None,
                            created_at=now,
                            updated_at=None,
                        )
                    )
                else:
                    await store.revoke_event_key(process, now)
            await store.commit()
        except BaseException:
            await store.rollback()
            raise
        return {"ready": True}

    @summary_aspect("Recover the original committed facts in intake order before accepting new traffic")
    async def recover_summary(
        self,
        params: PrepareParams,
        state: BaseState,
        box: ToolsBox,
        connections: Connections,
    ) -> PrepareResult:
        _ = params, state
        intake = cast(EventIntakeController, connections[INTAKE])
        store = cast(PluginsStorage, connections[PLUGINS_CONNECTION_KEY])
        recovered = 0
        request = InspectParams(writer="core", release="startup", ids=())
        while pending := (await intake.inspect(request)).pending:
            for record in pending:
                row = json.loads(cast(str, record.record))
                org = UUID(row["organization_id"])
                async with store.event_period(str(org), activating=True):
                    with approved_reads(
                        store, org, record.writer, record.release, offer=(row["event"], row["channel"], row["level"])
                    ):
                        snapshot = await box.run(
                            ReadRoutingAction,
                            RoutingParams(
                                organization=org,
                                writer=record.writer,
                                release=record.release,
                                event=row["event"],
                                channel=row["channel"],
                                level=row["level"],
                            ),
                            {INTAKE: intake},
                        )
                        await intake.submit(record.model_copy(update={"routing": snapshot.routing}))
                recovered += 1
        return PrepareResult(recovered=recovered)
