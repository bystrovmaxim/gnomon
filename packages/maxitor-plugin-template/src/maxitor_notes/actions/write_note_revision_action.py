"""A single publication plan shared by a draft and a restoration on their caller's connection."""

from dataclasses import replace
from datetime import datetime
from typing import Literal, cast
from uuid import UUID, uuid4

from maxitor_plugin_sdk.check_installation_write_action import (
    CheckInstallationWriteAction,
    CheckInstallationWriteParams,
)
from maxitor_plugin_sdk.installation_write_storage import WRITE
from maxitor_plugin_sdk.references import (
    OWNER,
    GuardReferenceRemovalAction,
    GuardReferenceRemovalParams,
    ReferenceObject,
    ReferenceRefusalError,
    ReferenceTargetCoreEntity,
)
from maxitor_plugin_sdk.roles import MemberRole
from pydantic import Field

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.context.ctx_constants import Ctx
from aoa.action_machine.exceptions.access_denied import AccessDenied
from aoa.action_machine.intents.access_control import FORBIDDEN_OBJECT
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
from maxitor_notes.actions.note_revision_plan import NoteRevisionPlan
from maxitor_notes.entities.note_change_entity import NoteChangeCoreEntity
from maxitor_notes.entities.note_conflict_entity import NoteConflictCoreEntity
from maxitor_notes.notes_domain import NotesDomain
from maxitor_notes.notes_refusal_error import NotesRefusalError
from maxitor_notes.storage.notes_storage import NOTES_CONNECTION_KEY
from maxitor_notes.storage.notes_storage_wrapper import NotesStorageWrapper


class WriteNoteRevisionParams(BaseParams):
    organization_id: UUID = Field(description="Organization resolved from the current account")
    item_id: str = Field(description="Item whose publication is changing")
    operation: str = Field(description="The owning public action recorded on version rows")
    title: str = Field(description="New revision title")
    comment: str = Field(description="New revision comment")
    release: str | None = Field(default=None, description="Optional label for a draft publication")
    back_revision: int | None = Field(default=None, ge=1, description="Historical revision to restore instead of the draft")
    resolutions: tuple[tuple[str, Literal["overwrite", "give_up"]], ...] = Field(default=(), description="Per-note conflict choices")


class WriteNoteRevisionResult(BaseResult):
    number: int = Field(ge=0, description="The resulting current revision number")
    changed_at: str = Field(description="The shared publication moment")
    published: bool = Field(description="False only when the draft contained nothing left to apply")


@meta(description="Apply an authorized change of the published set with its exact owner lifetimes", domain=NotesDomain)
@check_roles(MemberRole)
@connection(NotesStorageWrapper, key=NOTES_CONNECTION_KEY, description="Parent publication transaction")
@depends(GuardReferenceRemovalAction, mode=UseCase.extend, description="Close every removed lifetime only when none is in use")
@depends(CheckInstallationWriteAction, mode=UseCase.include, description="Verify the signed installation under the organization lock")
class WriteNoteRevisionAction(BaseAction[WriteNoteRevisionParams, WriteNoteRevisionResult]):
    """Publish and restore share the same locked comparison, protection and version writes."""

    @result_instance("owner", UUID, required=True)
    @regular_aspect("Hold write admission for the current installation before taking the Notes clock")
    async def admission_aspect(self, params: WriteNoteRevisionParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, UUID]:
        store = cast(NotesStorageWrapper, connections[NOTES_CONNECTION_KEY])
        admission = await store.reference_admission(params.organization_id)
        if not admission or admission.state.current_state != "open":
            raise NotesRefusalError("reference_unavailable", 409)
        await box.run(CheckInstallationWriteAction, CheckInstallationWriteParams(
            organization_id=params.organization_id, installation_id=admission.organization_plugin_id,
        ), {WRITE: store})
        return {"owner": admission.organization_plugin_id}

    @result_instance("plan", NoteRevisionPlan, required=True)
    @regular_aspect("Recheck membership and item under the organization publication clock")
    @context_requires(Ctx.User.user_id, "user.organization")
    async def clock_aspect(self, params: WriteNoteRevisionParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> dict[str, NoteRevisionPlan]:
        store = cast(NotesStorageWrapper, connections[NOTES_CONNECTION_KEY])
        org = str(params.organization_id)
        clock = await store.lock_publication_clock(org)
        person = str(ctx.get(Ctx.User.user_id))
        if await store.organization_of(str(ctx.get("user.organization")), person) != org or not await store.item_of(org, params.item_id):
            raise AccessDenied(FORBIDDEN_OBJECT)
        return {"plan": NoteRevisionPlan(cast(UUID, state["owner"]), clock.at, person)}

    @result_instance("plan", NoteRevisionPlan, required=True)
    @regular_aspect("Read the current revision and the live sides for this item only")
    async def publication_aspect(self, params: WriteNoteRevisionParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, NoteRevisionPlan]:
        plan = cast(NoteRevisionPlan, state["plan"])
        store = cast(NotesStorageWrapper, connections[NOTES_CONNECTION_KEY])
        org = str(params.organization_id)
        last = await store.latest_revision(org, params.item_id)
        number = last.number if last else 0
        if params.back_revision is not None and params.back_revision >= number:
            raise NotesRefusalError("not_a_past_revision", 422, revision=number)
        live = await store.current_notes(org, params.item_id)
        return {"plan": replace(plan, number=number, live=live)}

    @result_instance("plan", NoteRevisionPlan, required=True)
    @regular_aspect("Lock the private draft or compare the selected publication with the live set")
    async def changes_aspect(self, params: WriteNoteRevisionParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, NoteRevisionPlan]:
        plan = cast(NoteRevisionPlan, state["plan"])
        store = cast(NotesStorageWrapper, connections[NOTES_CONNECTION_KEY])
        org = str(params.organization_id)
        current = {note.id: note for note in plan.live}
        if params.back_revision is None:
            changes = await store.draft_changes(org, params.item_id, plan.person)
            if not changes:
                raise NotesRefusalError("nothing_to_publish", 409, revision=plan.number)
        else:
            past = await store.numbered_revision(org, params.item_id, params.back_revision)
            if not past:
                raise NotesRefusalError("not_a_past_revision", 422, revision=plan.number)
            selected = {n.id: n for n in await store.notes_of_item(org, params.item_id, past.at, None)}
            changes = [
                NoteChangeCoreEntity(note_id=key, state="changed", body=note.body, writer_id=note.writer_id,
                                     writer_name=note.writer_name, changed_at=plan.moment)
                for key, note in selected.items() if key not in current or current[key].body != note.body
            ]
            changes.extend(
                NoteChangeCoreEntity(note_id=key, state="deleted", body=note.body, writer_id=note.writer_id,
                                     writer_name="", changed_at=plan.moment)
                for key, note in current.items() if key not in selected
            )
        missing = tuple(change.note_id for change in changes if change.state == "changed" and change.note_id not in current)
        prior = await store.prior_notes(org, params.item_id, missing) if missing else ()
        return {"plan": replace(plan, changes=tuple(changes), prior=prior)}

    @result_instance("plan", NoteRevisionPlan, required=True)
    @regular_aspect("Resolve value conflicts before deciding which notes would be removed")
    async def choices_aspect(self, params: WriteNoteRevisionParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, NoteRevisionPlan]:
        plan = cast(NoteRevisionPlan, state["plan"])
        current = {note.id: note for note in plan.live}
        previous = {note.id: note for note in plan.prior}
        choices = dict(params.resolutions)
        applying = []
        conflicts = []
        for change in plan.changes:
            live = current.get(change.note_id)
            if params.back_revision is None and change.state != "new":
                if (change.state == "deleted" and not live) or (change.state == "changed" and live and live.body == change.body):
                    continue
                if not live or live.body != change.base_body:
                    other = current.get(change.note_id, previous.get(change.note_id))
                    conflicts.append(NoteConflictCoreEntity(
                        note_id=change.note_id, state=change.state, body=change.body, base_body=change.base_body,
                        published_body=live.body if live else None, published_by_name=other.changed_by if other else "",
                        published_at=other.since if other else "",
                    ))
                    if choices.get(change.note_id) == "give_up":
                        continue
            applying.append(change)
        if any(conflict.note_id not in choices for conflict in conflicts):
            raise NotesRefusalError("conflicts", 409, conflicts=[conflict.model_dump() for conflict in conflicts])
        return {"plan": replace(plan, applying=tuple(applying))}

    @result_instance("plan", NoteRevisionPlan, required=True)
    @regular_aspect("Lock and check the exact affected lifetimes together before any draft or note write")
    async def protection_aspect(self, params: WriteNoteRevisionParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, NoteRevisionPlan]:
        plan = cast(NoteRevisionPlan, state["plan"])
        store = cast(NotesStorageWrapper, connections[NOTES_CONNECTION_KEY])
        owner = plan.owner
        removed = tuple(sorted(c.note_id for c in plan.applying if c.state == "deleted"))
        if removed:
            targets = await store.reference_targets(params.organization_id, owner, "note", removed)
            if tuple(sorted(row.target_key for row in targets)) != removed:
                raise NotesRefusalError("reference_lifetime_mismatch", 409)
            try:
                await box.run(GuardReferenceRemovalAction, GuardReferenceRemovalParams(
                    organization_id=params.organization_id, owner_organization_plugin_id=owner, target_type="note",
                    targets=tuple(ReferenceObject(type="note", key=row.target_key, lifetime=row.id) for row in targets),
                    changed_at=datetime.fromisoformat(plan.moment),
                ), {OWNER: store})
            except ReferenceRefusalError as error:
                raise NotesRefusalError.from_reference(error) from error
        return {"plan": replace(plan, removed=removed)}

    @result_instance("plan", NoteRevisionPlan, required=True)
    @regular_aspect("Write only changed versions and allocate a new lifetime on first publication or reopening")
    async def versions_aspect(self, params: WriteNoteRevisionParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, NoteRevisionPlan]:
        plan = cast(NoteRevisionPlan, state["plan"])
        store = cast(NotesStorageWrapper, connections[NOTES_CONNECTION_KEY])
        current = {note.id: note for note in plan.live}
        previous = {note.id: note for note in plan.prior}
        applying = plan.applying
        org, person = str(params.organization_id), plan.person
        at = datetime.fromisoformat(plan.moment)
        for change in applying:
            key = change.note_id
            if key in plan.removed:
                await store.remove_note(org, key, at, person, params.operation)
            elif key in current:
                await store.replace_note(org, key, change.body, at, person, params.operation)
            else:
                prior = previous.get(key)
                if change.state != "new" and prior is None:
                    raise NotesRefusalError("no_such_note", 404)
                await store.insert_note(org, params.item_id, key, prior.writer_id if prior else change.writer_id, change.body,
                                        at, person, params.operation, datetime.fromisoformat(prior.written) if prior else None)
                await store.create_reference_target(ReferenceTargetCoreEntity.partial(
                    id=uuid4(), organization_id=params.organization_id, owner_organization_plugin_id=plan.owner,
                    target_type="note", target_key=key, closed_at=None, created_at=at, updated_at=None,
                ))
        return {"plan": plan}

    @summary_aspect("Write the next numbered publication and clear only the member's reviewed draft")
    async def revision_summary(self, params: WriteNoteRevisionParams, state: BaseState, box: ToolsBox, connections: Connections) -> WriteNoteRevisionResult:
        plan = cast(NoteRevisionPlan, state["plan"])
        store = cast(NotesStorageWrapper, connections[NOTES_CONNECTION_KEY])
        org, person = str(params.organization_id), plan.person
        at = datetime.fromisoformat(plan.moment)
        number = plan.number
        published = bool(plan.applying) or params.back_revision is not None
        if published:
            number += 1
            await store.write_revision(org, params.item_id, number, params.title, params.comment, params.release,
                                       at, person, params.operation, params.back_revision)
        if params.back_revision is None:
            for change in plan.changes:
                await store.discard_change(org, person, change.note_id, at, person, params.operation)
        return WriteNoteRevisionResult(number=number, published=published, changed_at=plan.moment)
