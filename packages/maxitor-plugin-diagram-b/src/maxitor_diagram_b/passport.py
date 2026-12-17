"""Read the plugin identity from the distribution."""

from pathlib import Path
from typing import Any

import yaml

PASSPORT = Path(__file__).with_name("maxitor-plugin.yaml")


def read_passport() -> dict[str, Any]:
    document: dict[str, Any] = yaml.safe_load(PASSPORT.read_text(encoding="utf-8"))
    return document
