"""One fault per installer process. The production build has no test configuration switches."""

import asyncio
import os
import sys
from pathlib import Path
from unittest.mock import patch

from maxitor.plugin_installer import setup
from maxitor.plugin_installer.extensions import provision, publication, setup_action


def main():
    fault, profile = sys.argv[1:]
    original = publication.switch
    build = setup_action.build_candidate
    launch = asyncio.create_subprocess_exec

    def switch(link, candidate):
        if fault == "after":
            original(link, candidate)
        os._exit(86)

    async def barrier(candidate, release):
        await build(candidate, release)
        folder = candidate.parent.parent
        (folder / f"waiting-{candidate.name}").touch()
        async with asyncio.timeout(90):
            while len(list(folder.glob("waiting-*"))) < 2:
                await asyncio.sleep(0.05)

    async def lose_reply(*args, **kwargs):
        assert kwargs["env"] == {"PATH": os.defpath}
        assert "maxitor.core.extensions.prepare_settings" in args
        # Close the reading end before the private operation can acknowledge its write.
        reader, writer = os.pipe()
        os.close(reader)
        try:
            kwargs["stdout"] = writer
            return await launch(*args, **kwargs)
        finally:
            os.close(writer)

    if fault in ("before", "after"):
        hook = patch.object(publication, "switch", switch)
    elif fault == "concurrent":
        hook = patch.object(setup_action, "build_candidate", barrier)
    elif fault == "transfer":
        hook = patch.object(asyncio, "create_subprocess_exec", lose_reply)
    elif fault == "write":
        hook = patch.object(publication, "durable_file", side_effect=OSError("stand write failure"))
    elif fault == "transaction":
        # Force failure after the real ledger DDL, inside the same provisioning transaction.
        script = Path("/stand/deployment/broken.sql")
        script.write_text(provision._LEDGER.read_text() + "\nSELECT 1 / 0;\n")
        hook = patch.object(provision, "_LEDGER", script)
    else:
        raise ValueError(fault)
    with hook:
        return setup.main(["--profile", profile])


if __name__ == "__main__":
    raise SystemExit(main())
