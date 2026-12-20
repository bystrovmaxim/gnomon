"""Read the reviewed identity and use tuples of this one private wheel."""

from pathlib import Path

import yaml
from maxitor_plugin_sdk.references import reference_declarations

SOURCE = Path(__file__).with_name("maxitor-plugin.yaml")
PASSPORT = yaml.safe_load(SOURCE.read_text(encoding="utf-8"))
PREFIX = f"/p/{PASSPORT['name']}/api/{{organization}}"
DECLARED = reference_declarations(PASSPORT)
SOURCE_TYPE = DECLARED.uses[0].source
SLOTS = {
    "task": (("attachment", "brief", "Review brief"), ("attachment", "support", "Support plan")),
    "project": (("brief", "brief", "Project brief"),),
    "calendar_entry": (("supporting_note", "note", "Supporting note"), ("related_task", "task", "Related task")),
}[SOURCE_TYPE]
CAPTION = {"task": "Due 22 Dec", "project": "Release 4.27", "calendar_entry": "22 Dec · 10:00–10:45"}[SOURCE_TYPE]
