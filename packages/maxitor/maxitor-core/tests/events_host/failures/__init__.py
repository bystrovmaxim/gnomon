"""Run the eighteen destructive cases exclusively on disposable fixtures."""

import asyncio

from . import delivery, intake, intervention, lifecycle, writer


async def exercise(root, state):
    evidence = await writer.exercise(root, state)
    evidence.update(await intake.exercise(root, state))
    evidence[11] = await delivery.late(root, state, "retry")
    receipt = await delivery.receiver_death(root, state)
    evidence[12] = dict(attempts=receipt["attempts"], effects=receipt["effects"])
    evidence[13] = dict(days=receipt["days"], retained=receipt["actual"])
    evidence.update(await intervention.exercise(root, state))
    competition = evidence[15]
    evidence[10] = dict(attempts=competition.pop("attempts"), completed=competition["actual"])
    evidence.update(await lifecycle.exercise(root, state))
    assert sorted(evidence) == list(range(1, 19))
    return dict(sorted(evidence.items()))


def check(root, state):
    return asyncio.run(exercise(root, state))
