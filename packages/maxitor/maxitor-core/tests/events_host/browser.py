"""Pipe-only browser fixture. No control routes on the web server or production gateway."""

import asyncio
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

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
    from tests.events_host import journal
    from tests.events_host.controls import Actor
    from tests.events_host.scenario import fresh

    for late in (False, True):
        async with fresh(root, state, "browser") as (db, conn, _):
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
                        answer(await journal.issue(plugins, data, db, conn, command["action"], command.get("value")))
                    else:
                        reader.process.stdin.write(line)
                        reader.process.stdin.flush()
                        answer(json.loads(await asyncio.to_thread(reader.process.stdout.readline)))
                else:
                    return
            finally:
                reader.kill()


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
