# packages/maxitor/maxitor-core/maxitor/core/plugins/actions/check_version_action.py
"""
CheckVersionAction — the installer checks one draft version: active, rejected with the reason, or still draft.

::

    the wheel ──► in the store by its sha256? ── no ──► download it (limits, allowed hosts) ──► store it
        │                                                    └── timeout / unreachable ──► stays draft, with the reason
        ▼
    read it as a zip only ──► passport 3–7 ──► schema.yaml ──► navigation, its sources and its attachments to the core
        ──► keys to the core ──► the core's range
        ──► its id and name are free, or the plugin is the same owner's ──► active
    any fault ──► rejected, with its reason

A version is added under a plugin that waits for it (``pending.<version id>``): the check gives that plugin the id,
name, title and description of the passport, or moves the version under the plugin of the same owner that already has
that id. A plugin's id and name are unique across the marketplace, private plugins included (FR-011).
"""

from __future__ import annotations

import json
from collections.abc import Callable
from importlib.metadata import version as package_version
from typing import Any, Literal, cast

import yaml
from maxitor.core.errors import ConflictError
from maxitor.core.plugins.actions.check_event_inventory_action import CheckEventInventoryAction, EventInventoryParams
from maxitor.core.plugins.core_keys import CoreKeysError, core_keys
from maxitor.core.plugins.events import DownloadTimedOutEvent, VersionActivatedEvent, VersionRejectedEvent
from maxitor.core.plugins.gateways.wheel_source_gateway import (
    WHEEL_SOURCE_CONNECTION_KEY,
    WheelSourceError,
    WheelSourceGateway,
)
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.plugins.storage.wheel_storage import (
    WHEELS_CONNECTION_KEY,
    WheelHashError,
    WheelStorage,
    WheelTooLargeError,
)
from maxitor.core.plugins.tree_builder import Node, TreeRefusedError, check_version
from maxitor.core.plugins.wheel import WheelContents, WheelRefusedError, read_wheel
from maxitor_plugin_sdk.checks import passport_problems, passport_role_problems
from maxitor_plugin_sdk.compat import PluginPassport, build_refusals
from maxitor_plugin_sdk.core_target import select_core
from maxitor_plugin_sdk.plugin_requirements import check_separate_plugins
from maxitor_plugin_sdk.plugin_schema import PluginSchemaError
from maxitor_plugin_sdk.references import reference_status
from packaging.specifiers import InvalidSpecifier, SpecifierSet
from pydantic import Field

from aoa.action_machine.exceptions.handle_error import HandleError
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.emits import emits
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.logging import Channel
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox

#: A waiting plugin's id starts with this; the check replaces it with the passport's.
PENDING = "pending."


class VersionRejectedError(Exception):
    """The version fails its check; ``reason`` is the code the event carries, ``detail`` what the page shows."""

    def __init__(self, reason: str, detail: str) -> None:
        super().__init__(detail)
        self.reason = reason
        self.detail = detail


class CheckParams(BaseParams):
    """One draft version."""

    version_id: str = Field(description="The version to check")


class CheckResult(BaseResult):
    """How the check ended."""

    state: Literal["active", "rejected", "draft", "gone", "busy"] = Field(
        description="active; rejected with its reason; draft when the wheel could not be had yet; gone when the"
        " version is no longer a draft; busy when another installer is checking it",
    )


#: What the frontend's sources must hold: the core builds them strictly by the lock file.
SOURCE_FILES = ("package.json", "package-lock.json")
#: What they must not hold: installed packages and a built site, which the core makes itself.
NOT_SOURCES = ("node_modules", ".next", "_web")


def _source_problem(sources: frozenset[str]) -> str | None:
    """Why the wheel's frontend sources cannot be built, or ``None``."""
    for name in SOURCE_FILES:
        if name not in sources:
            return f"frontend.source holds no {name}; the core builds the frontend strictly by its lock file"
    for path in sorted(sources):
        top = path.split("/", 1)[0]
        if top in NOT_SOURCES or path == "server.js":
            return f"frontend.source holds {top}; the wheel carries the sources only, the core builds the site"
    return None


def _nodes(contents: WheelContents) -> list[Node]:
    """Every node of the version's navigation, when the rules one file shows hold; raise ``VersionRejectedError``."""
    text = contents.file((contents.passport.get("frontend") or {}).get("navigation"))
    if text is None:
        raise VersionRejectedError("navigation", "the passport's navigation file is not in the wheel")
    try:
        return check_version(
            str(contents.passport["name"]), yaml.safe_load(text), contents.actions, passport=contents.passport
        )
    except TreeRefusedError as error:
        raise VersionRejectedError("navigation", error.reason) from None


def inspect(contents: WheelContents) -> tuple[dict[str, Any], list[Node]]:
    """The passport and the navigation's nodes of a wheel that passes every rule a wheel alone can show; raise ``VersionRejectedError``."""
    passport = contents.passport
    if passport.get("passport") == 1:
        raise VersionRejectedError(
            "passport", "passport 1 carries migrations; Maxitor builds tables from schema.yaml since passport 2"
        )
    if passport.get("passport") == 2:
        raise VersionRejectedError(
            "passport",
            f"the passport is format 2; the core {package_version('maxitor')} reads format 3 — the frontend ships as sources (frontend.source)",
        )
    problems = passport_problems(passport)
    if problems:
        raise VersionRejectedError("passport", problems[0])
    source_problem = _source_problem(contents.sources)
    if source_problem:
        raise VersionRejectedError("frontend", source_problem)
    roles = passport_role_problems(passport)
    if roles:
        raise VersionRejectedError("passport", roles[0])
    if contents.dist_version and contents.dist_version != passport["version"]:
        raise VersionRejectedError(
            "passport", f"the passport says {passport['version']}, the wheel {contents.dist_version}"
        )
    try:
        schema = contents.plugin_schema()
        core_keys(contents.file(passport.get("database", {}).get("foreign_keys")), schema)
    except PluginSchemaError as error:
        raise VersionRejectedError("schema", error.problems[0]) from None
    except CoreKeysError as error:
        raise VersionRejectedError("foreign_keys", str(error)) from None
    nodes = _nodes(contents)
    core = package_version("maxitor")
    try:
        fits = SpecifierSet(passport["requires"]["maxitor"]).contains(core, prereleases=True)
    except InvalidSpecifier:
        fits = False
    if not fits:
        raise VersionRejectedError(
            "core_range", f"the plugin needs core {passport['requires']['maxitor']}; this core is {core}"
        )
    return passport, nodes


@meta(
    description="Check a draft plugin version: its wheel, passport, tables, navigation and the core's range",
    domain=PluginsDomain,
)
@check_roles(InstallerRole)
@depends(CheckEventInventoryAction, mode=UseCase.extend, description="Check the reviewed event declarations")
@connection(PluginRegistryStorage, key=REGISTRY, description="The schema plugins, as maxitor_installer")
@connection(WheelStorage, key=WHEELS_CONNECTION_KEY, description="The wheels Maxitor keeps, by SHA-256")
@connection(WheelSourceGateway, key=WHEEL_SOURCE_CONNECTION_KEY, description="Where wheels are downloaded from")
class CheckVersionAction(BaseAction[CheckParams, CheckResult]):
    """
    AI-CORE-BEGIN
    ROLE: Decide whether a version may be installed.
    CONTRACT: active when the wheel, its passport, schema.yaml, navigation, keys and the core's range hold and its
        id and name are free; rejected with the reason otherwise; draft with the reason while the wheel cannot be had.
    INVARIANTS: The wheel is only read, never run; it is kept by its hash before it is read.
    AI-CORE-END
    """

    @result_instance("draft", dict, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Claim the draft and obtain the exact wheel under its session lock")
    async def wheel_aspect(
        self, params: CheckParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = state, box
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        key = f"check:{params.version_id}"
        if not await store.try_hold(key):
            return {"draft": {"state": "busy"}}
        try:
            found = await store.version(params.version_id)
            if found is None or found["state"] != "draft":
                return {"draft": {"state": "gone"}}
            wheels = cast(WheelStorage, connections[WHEELS_CONNECTION_KEY])
            data = wheels.read(found["sha256"])
            if data is None:
                if str(found["purl"]).startswith("pkg:generic/"):
                    raise VersionRejectedError("not_a_wheel", "the uploaded wheel is not in the store")
                gateway = cast(WheelSourceGateway, connections[WHEEL_SOURCE_CONNECTION_KEY])
                try:
                    data = await gateway.download(found["purl"])
                    wheels.put(data, found["sha256"])
                except WheelHashError as error:
                    raise VersionRejectedError("hash", str(error)) from None
                except WheelTooLargeError as error:
                    raise VersionRejectedError("too_large", str(error)) from None
            return {"draft": {"found": found, "wheel": data}}
        except WheelSourceError as error:
            status = "rejected" if error.reason in ("closed_repository", "too_large") else "draft"
            return {"draft": {"state": status, "found": found, "reason": error.reason, "detail": error.detail}}
        except VersionRejectedError as error:
            return {"draft": {"state": "rejected", "found": found, "reason": error.reason, "detail": error.detail}}
        except BaseException:
            await store.release(key)
            raise

    @result_instance("draft", dict, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Check the wheel and resolve the permitted marketplace identity")
    async def identity_aspect(
        self, params: CheckParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = box
        draft = cast(dict[str, Any], state["draft"])
        if "state" in draft:
            return {"draft": draft}
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        found = draft["found"]
        try:
            contents = read_wheel(draft["wheel"], expected_sha256=found["sha256"])
            passport, nodes = inspect(contents)
            owner = found["owner_organization_id"]
            same_id = await store.plugin_by_passport(passport["id"])
            target = found["plugin_id"]
            if same_id is not None and same_id["id"] != found["plugin_id"]:
                if same_id["owner_organization_id"] != owner:
                    raise VersionRejectedError("id_taken", f"the id {passport['id']} is already in the marketplace")
                target = same_id["id"]
            same_name = await store.plugin_by_name(passport["name"])
            if same_name is not None and same_name["passport_id"] != passport["id"]:
                raise VersionRejectedError("name_taken", f"the name {passport['name']} is already in the marketplace")
            return {"draft": {"found": found, "contents": contents, "nodes": nodes, "target": target}}
        except (VersionRejectedError, WheelRefusedError) as error:
            return {"draft": {"state": "rejected", "found": found, "reason": error.reason, "detail": error.detail}}
        except BaseException:
            await store.release(f"check:{params.version_id}")
            raise

    @result_instance("draft", dict, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Check declared uses and identify owners whose distribution names need local evidence")
    async def references_aspect(
        self, params: CheckParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = box
        draft = cast(dict[str, Any], state["draft"])
        if "state" in draft:
            return {"draft": draft}
        try:
            contents = cast(WheelContents, draft["contents"])
            candidate = PluginPassport.of(contents.passport)
            if candidate.references != contents.references:
                raise ValueError("declarations differ from the reviewed wheel")
            owners = set()
            for use in contents.references.uses:
                if reference_status(candidate, use, None) != "missing":
                    raise ValueError(f"{use.owner}.{use.target}: undeclared use")
                owners.add(use.owner)
            packages = contents.packages - {"maxitor-plugin-sdk"}
            return {"draft": draft | {"candidate": candidate, "owners": sorted(owners) if packages else []}}
        except (LookupError, ValueError) as error:
            return {"draft": {"state": "rejected", "found": draft["found"], "reason": "references", "detail": str(error)}}
        except BaseException:
            await cast(PluginRegistryStorage, connections[REGISTRY]).release(f"check:{params.version_id}")
            raise

    @cast(Callable[[Any], Any], result_instance("draft", dict))
    @regular_aspect("Admit the draft against the locked inventory and publish all declarations atomically")
    async def admission_aspect(self, params: CheckParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        draft = cast(dict[str, Any], state["draft"])
        if "state" in draft:
            return {"draft": draft}
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        found = draft["found"]
        contents = cast(WheelContents, draft["contents"])
        passport = contents.passport
        try:
            async with store.transaction():
                await store.deployment_guard()
                current = await store.version(found["id"])
                if current is None or current["state"] != "draft":
                    return {"draft": {"state": "gone"}}
                try:
                    target_core = select_core(package_version("maxitor"))
                    issues = build_refusals(target_core.passport, draft["candidate"])
                    if issues:
                        raise VersionRejectedError(issues[0].kind, issues[0].message)
                    await box.run(
                        CheckEventInventoryAction,
                        EventInventoryParams(
                            candidate=json.dumps(passport),
                            contract=json.dumps(contents.contract) if contents.contract else "",
                            digest=found["sha256"],
                            distribution=contents.dist_name,
                            core_version=target_core.passport.version,
                            core_writer=target_core.writer,
                        ),
                        {REGISTRY: store},
                    )
                except ConflictError as error:
                    raise VersionRejectedError(error.reason, str(error.details["detail"])) from None
                except (LookupError, ValueError) as error:
                    raise VersionRejectedError("event_contract", str(error)) from None
                # The inventory lock taken by CheckEventInventoryAction lasts until publication commits.
                owners = (
                    await store.reference_owner_releases(found["owner_organization_id"], draft["owners"])
                    if draft["owners"] else ()
                )
                wheels = cast(WheelStorage, connections[WHEELS_CONNECTION_KEY])
                distributions = []
                for owner in owners:
                    plugin = owner.plugin.entity
                    try:
                        peer = wheels.contents(owner.sha256)
                    except (OSError, ValueError):
                        raise VersionRejectedError("references", "cannot verify the owner wheel") from None
                    if (plugin is None or peer.passport.get("id") != plugin.passport_id
                            or peer.dist_version != owner.version):
                        raise VersionRejectedError("references", "owner wheel differs from the reviewed release")
                    distributions.append((plugin.passport_id, peer.dist_name))
                try:
                    check_separate_plugins(contents.packages, distributions)
                except ValueError as error:
                    raise VersionRejectedError("references", str(error)) from None
                await store.publish_release(found, draft["target"], contents, draft["nodes"], type(self).__name__)
            return {"draft": {"state": "active", "found": found, "passport": passport}}
        except VersionRejectedError as error:
            draft = {"state": "rejected", "found": found, "reason": error.reason, "detail": error.detail}
        except HandleError as error:
            draft = {
                "state": "rejected",
                "found": found,
                "reason": "passport",
                "detail": f"the marketplace refused the version: {error.__cause__ or error}",
            }
        except BaseException:
            await store.release(f"check:{params.version_id}")
            raise
        return {"draft": draft}

    @result_instance("verdict", dict, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Record a refusal after rollback and release only the claim owned by this worker")
    async def verdict_aspect(self, params: CheckParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        draft = cast(dict[str, Any], state["draft"])
        if draft["state"] == "busy":
            return {"verdict": draft}
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        try:
            if draft["state"] in ("gone", "active"):
                return {"verdict": draft}
            found = draft["found"]
            async with store.transaction():
                changed = await store.plugin_lock(found["plugin_id"])
                checked = {"checked_at": changed} if draft["state"] == "rejected" else {}
                reason = f"{draft['reason']}: {draft['detail']}"
                await store.update(
                    "plugin_version",
                    {"id": found["id"]},
                    {"state": draft["state"], "reason": reason[:500], "updated_at": changed, **checked},
                    changed,
                    None,
                    type(self).__name__,
                )
            return {"verdict": draft}
        finally:
            await store.release(f"check:{params.version_id}")

    @summary_aspect("Report the recorded verdict after the transaction has finished")
    @emits(VersionActivatedEvent, VersionRejectedEvent, DownloadTimedOutEvent)
    async def check_summary(
        self, params: CheckParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> CheckResult:
        _ = params, connections
        verdict = cast(dict[str, Any], state["verdict"])
        status = verdict["state"]
        if status in ("busy", "gone"):
            return CheckResult(state=status)
        found = verdict["found"]
        if status == "draft":
            await box.warning(
                Channel.business,
                "The wheel of {%var.version_id} could not be had: {%var.reason}",
                DownloadTimedOutEvent(version_id=found["id"], purl=found["purl"], reason=verdict["reason"]),
            )
        elif status == "rejected":
            await box.warning(
                Channel.business,
                "Version {%var.version_id} rejected: {%var.reason}",
                VersionRejectedEvent(version_id=found["id"], purl=found["purl"], reason=verdict["reason"]),
            )
        else:
            passport = verdict["passport"]
            await box.info(
                Channel.business,
                "Version {%var.passport_id} {%var.version} is active",
                VersionActivatedEvent(version_id=found["id"], passport_id=passport["id"], version=passport["version"]),
            )
        return CheckResult(state=status)
