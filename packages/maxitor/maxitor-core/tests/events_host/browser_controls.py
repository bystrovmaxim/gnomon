"""Add local-only commands to the newly named private browser fixtures before evidence is built."""

import re
import shutil
from pathlib import Path


def install_controls(source: Path, *, writer: bool) -> None:
    kind = "writer" if writer else "observer"
    if not re.fullmatch(rf"optional_{kind}_[0-9a-f]{{10}}", source.name):
        raise ValueError("Expected a private browser release")
    app = source / "app.py"
    text = app.read_text()
    if writer:
        original = "        async with runtime:\n            yield"
        replacement = "        async with runtime:\n            _app.state.sender = runtime.sender\n            yield"
    else:
        claim = "        async with store.write_transaction():\n            claim = await box.run(ClaimEventAction,"
        if not text.count(claim) or text.count(claim) != text.count("@event_receiver"):
            raise ValueError("An observer no longer claims the delivery in its own transaction")
        text = text.replace(claim, "        await before_claim(organization)\n" + claim)
        original = "from .storage import ObservationStorage, ObserverDomain"
        replacement = "from .browser_control import before_claim\n" + original
    if text.count(original) != 1:
        raise ValueError("The event fixture entry point changed")
    shutil.copyfile(Path(__file__).parent / "fixtures" / f"browser_{kind}.py", source / "browser_control.py")
    app.write_text(text.replace(original, replacement))
