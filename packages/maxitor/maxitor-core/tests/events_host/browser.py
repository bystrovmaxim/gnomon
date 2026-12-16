"""Pipe-only browser fixture. No control routes on the web server or production gateway."""

import asyncio
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import asyncpg

HERE = Path(__file__).resolve().parent
if __name__ == "__main__":
    sys.path.insert(0, str(HERE.parent.parent))
    from tests.events_host import installation
    from tests.extension_host.build_probe import ROOT, wheel
else:
    from tests.extension_host.build_probe import ROOT, wheel

    from . import installation


def answer(value):
    print("BROWSER " + json.dumps(value), flush=True)


async def serve(root, state):
    from tests.events_host import capacity, capacity_history, journal
    from tests.events_host.controls import Actor
    from tests.events_host.scenario import fresh

    for late in (False, True):
        async with fresh(root, state, "browser", track_commits=True) as (db, conn, _):
            plugins, data = await journal.prepare(root, db, conn, late)
            data["browser"] = True
            reader = Actor(root, "read.py", dsn=plugins.dbs["journal"], grant=plugins.grant)
            try:
                answer({"ready": True, "late": late})
                while line := await asyncio.to_thread(sys.stdin.readline):
                    command = json.loads(line)
                    if command["op"] == "stop":
                        return
                    if command["op"] == "next":
                        break
                    if command["op"] == "issue":
                        result = await journal.issue(plugins, data, db, conn, command["action"], command.get("value"))
                        reader_db = await asyncpg.connect(plugins.dbs["journal"])
                        try:
                            committed = await reader_db.fetchval(
                                "SELECT pg_xact_commit_timestamp(xmin) FROM event_log_entries WHERE id=$1", result["id"]
                            )
                        finally:
                            await reader_db.close()
                        answer(dict(result, commit=capacity_history.stamp(committed)))
                    else:
                        reader.process.stdin.write(line)
                        reader.process.stdin.flush()
                        answer(json.loads(await asyncio.to_thread(reader.process.stdout.readline)))
                else:
                    return
            finally:
                reader.kill()

    for size in capacity.SIZES:
        async with capacity_history.history(root, state, size) as journal_view:
            answer(journal_view.descriptor())
            while line := await asyncio.to_thread(sys.stdin.readline):
                command = json.loads(line)
                if command["op"] == "stop":
                    return
                if command["op"] == "next":
                    break
                if command["op"] == "finish":
                    await journal_view.finish()
                    answer(journal_view.descriptor())
                else:
                    assert command["op"] == "read"
                    answer(await asyncio.to_thread(journal_view.reader.exchange, command))
            else:
                return
    answer({"sizes": capacity.SIZES})
    if line := await asyncio.to_thread(sys.stdin.readline):
        command = json.loads(line)
        if command["op"] == "report":
            samples = {int(k): v for k, v in command["samples"].items()}
            answer({"largest": capacity.largest(samples)})
            await asyncio.to_thread(sys.stdin.readline)


def main():
    from zipfile import ZipFile

    installation.local_only()
    with TemporaryDirectory() as temp:
        root = Path(temp)
        state = installation.claim(root)
        for project in ("maxitor-plugin-template", "maxitor-plugin-event-log", "maxitor-extension-events"):
            directory = root / ("package" if project.endswith("-events") else "plugins")
            wheel(ROOT / "packages" / project, directory)
        for artifact in root.glob("*/*.whl"):
            with ZipFile(artifact) as archive:
                archive.extractall(artifact.parent)
        installation.bind_fixtures(root)
        asyncio.run(serve(root, state))


if __name__ == "__main__":
    main()
