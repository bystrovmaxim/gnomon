"""Run the complete protected-link acceptance suite on the pinned private stand."""

import asyncio

from . import (
    reference_adoption,
    reference_build,
    reference_cost,
    reference_failures,
    reference_maintenance,
    reference_notes,
    reference_prerequisites,
    reference_races,
)
from .reference_case import ReferenceCase
from .reference_database import layout


async def exercise(root, state, split):
    """Start each independent scenario with a fresh registry and private participant databases."""
    result = {}
    for name, driver in (
        ("adoption", reference_adoption),
        ("prerequisites", reference_prerequisites),
        ("notes", reference_notes),
        ("races", reference_races),
        ("failures", reference_failures),
        ("maintenance", reference_maintenance),
    ):
        async with layout(root, state, split) as host:
            if driver is not reference_adoption:
                await host.install_calendar()
            async with ReferenceCase(root, host) as case:
                result[name] = await driver.check(case)
                assert result[name]
        print(f"Verified {name} on {'split' if split else 'shared'} storage", flush=True)
    async with layout(root, state, split) as host:
        result["cost"] = await reference_cost.check(root, host)
    return result


def check(root, state):
    """Keep the report free of connection details, credentials and object content."""
    report = {"packages": reference_build.review(root), "receipt": asyncio.run(reference_notes.receipt(root, state))}
    for name, split in (("shared", False), ("split", True)):
        run = asyncio.run(exercise(root, state, split))
        report[name] = run
        installation = run["maintenance"]
        assert installation["clusters"] == 1 + int(split)
        assert len(set(installation["roles"].values())) == 4
        cases = run["cost"]["cases"]
        assert len(cases) == 8
        assert {(c["consumers"], c["workers"], c["targets"]) for c in cases} == {
            (consumers, workers, targets) for consumers in (1, 32) for workers in (1, 16) for targets in (1, 32)
        }
        assert all(c["completed"] == 1000 and c["refused"] == 800 for c in cases)
    assert report["shared"]["maintenance"]["ddl"] == report["split"]["maintenance"]["ddl"]
    return report
