"""Inject verified inputs and stop the actual setup and preflight paths at their policy decision."""

import asyncio
from contextlib import AsyncExitStack, ExitStack
from itertools import permutations
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from maxitor.core.extensions import preflight
from maxitor.core.extensions.stand.private_read import registry
from maxitor.plugin_installer.extensions import review
from maxitor_plugin_sdk.extensions.catalog import decide_grants

from .contracts import PAIR, SOCKET, claim, target


class DecisionReachedError(Exception):
    """Do not continue to private storage, imports or staging."""


def decision(stage, capacity, order):
    build = target(capacity, PAIR)
    rights = {"probe": ("version",), "probe_peer": ()}
    records = {}
    for key in order:
        entry = SimpleNamespace(id=key, sockets={SOCKET: rights[key]})
        passport = claim(key, rights[key])
        records[key] = SimpleNamespace(entry=entry, passport=passport, wheel=SimpleNamespace(passport=passport))

    def capture(host, candidates, permissions, **kwargs):
        assert permissions == {k: {SOCKET: v} for k, v in rights.items()}
        result = decide_grants(host, candidates, permissions, **kwargs)
        assert result == {"probe": {SOCKET: {"version"}}, "probe_peer": {SOCKET: set()}}
        raise DecisionReachedError

    with ExitStack() as stack:
        stack.enter_context(patch.object(stage, "decide_grants", capture))
        if stage is review:
            entries = [{"id": k, "package": "maxitor-" + k} for k in order]
            inputs = SimpleNamespace(entries=entries, core=SimpleNamespace(data=b"", version=build.passport.version))
            stack.enter_context(patch.object(stage, "load", return_value=inputs))
            stack.enter_context(patch.object(stage, "_dependencies", return_value=set()))
            stack.enter_context(patch.object(stage, "core_from_bytes", return_value=build))
            stack.enter_context(patch.object(stage, "_extension", side_effect=lambda _, item: records[item["id"]]))
            stage.review(Path("in-memory"))
        else:
            lock = SimpleNamespace(extensions=tuple(v.entry for v in records.values()))
            selection = Mock()
            selection.lock.return_value = lock
            host = Mock()
            host.enabled = AsyncMock(return_value=[])
            host.build.return_value = (build, registry(capacity, PAIR))
            stack.enter_context(patch.object(stage, "_folders"))
            stack.enter_context(patch.object(stage, "_review", side_effect=lambda _, item: records[item.id]))
            asyncio.run(stage.preflight(selection, host, None, AsyncExitStack()))
        raise AssertionError("Stage skipped the grant decision")


def run():
    for stage in (review, preflight):
        for order in permutations(PAIR):
            for capacity in (1, 2):
                try:
                    decision(stage, capacity, order)
                except DecisionReachedError:
                    assert capacity == 2
                    result = "probe=version, probe_peer=connection only"
                except ValueError as error:
                    assert capacity == 1
                    result = str(error)
                    assert result == "capacity_exceeded: probe-read permits 1, requested by probe, probe_peer"
                print(stage.__name__.split(".")[-1], order, capacity, result)
