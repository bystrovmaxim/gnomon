"""Read just the published note identities for a held installation."""

from typing import cast

from maxitor_plugin_sdk.references.reference_domain_inventory import (
    ReferenceDomainInventoryParams,
    ReferenceDomainInventoryResult,
)
from maxitor_plugin_sdk.references.reference_maintenance_role import ReferenceMaintenanceRole

from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from maxitor_notes.notes_domain import NotesDomain
from maxitor_notes.storage.notes_storage import NOTES_CONNECTION_KEY, NotesStorage


@meta(description="Inventory live publications for protected note adoption", domain=NotesDomain)
@check_roles(ReferenceMaintenanceRole)
@connection(NotesStorage, key=NOTES_CONNECTION_KEY, description="The reviewed release's local Notes database")
class InventoryPublishedNotesAction(BaseAction[ReferenceDomainInventoryParams, ReferenceDomainInventoryResult]):
    @summary_aspect("Verify the hold and enumerate only published rows on this transaction")
    async def publications_summary(
        self, params: ReferenceDomainInventoryParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> ReferenceDomainInventoryResult:
        store = cast(NotesStorage, connections[NOTES_CONNECTION_KEY])
        party = params.participant
        await store.begin()
        try:
            held = await store.reference_admission(party.organization_id, party.installation_id)
            if not held or held.state.current_state != "held" or (
                held.maintenance_operation_id != params.operation_id or held.admission_epoch != params.epoch
            ):
                raise ValueError("stale reference admission")
            notes = await store.published_reference_targets(party.organization_id)
            await store.commit()
        except BaseException:
            await store.rollback()
            raise
        return ReferenceDomainInventoryResult(scope=params, targets=tuple(("note", n.id) for n in notes))
