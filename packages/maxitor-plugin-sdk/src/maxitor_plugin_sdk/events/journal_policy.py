"""Review the sole organization-wide receiver separately from approval of an installation."""

import configparser
from collections.abc import Mapping
from typing import Any

from packaging.utils import canonicalize_name

from maxitor_plugin_sdk.events.envelope import shape
from maxitor_plugin_sdk.events.journal_event import JournalEvent

JOURNAL_ID = "io.github.bystrovmaxim.event-log"
DISTRIBUTION = "maxitor-plugin-event-log"
PATH = "/events/organization"


def journal_entry(raw: bytes, owner: str) -> None:
    """Bind the reviewed package to its exact plugin entry and module."""
    parser = configparser.ConfigParser(interpolation=None, delimiters=("=",))
    parser.optionxform = str  # type: ignore[method-assign, assignment]  # Entry points are case sensitive.
    try:
        parser.read_string(raw.decode())
        entries = dict(parser.items("maxitor.plugins"))
    except (configparser.Error, UnicodeError):
        raise ValueError("invalid journal entry point") from None
    if parser.defaults() or owner != "maxitor_event_log" or entries != {"event_log": owner}:
        raise ValueError("unexpected journal entry point")


def check_journal(passport: Mapping[str, Any], distribution: str, inputs: list[dict[str, Any]]) -> None:
    """A valid declaration can be presented for approval. It conveys no authority."""
    events = passport["events"]
    if (passport["id"], passport["name"], canonicalize_name(distribution)) != (JOURNAL_ID, "event_log", DISTRIBUTION):
        raise ValueError("journal requires the reviewed Event Log distribution")
    if events != {"journal": {"scope": "organization", "receiver": PATH}} or "approved" in passport:
        raise ValueError("journal requires a single organization receiver without an approval claim")
    if len(inputs) != 1 or shape(inputs[0]) != shape(JournalEvent.model_json_schema()):
        raise ValueError("journal envelope must be JournalEvent")


def approved(
    grant: Mapping[str, Any] | None, *, organization: str, installation: str, version: str, digest: str
) -> bool:
    """Only the authoritative open interval for this exact installation is applicable."""
    return (
        grant is not None
        and grant["ended_at"] is None
        and (
            str(grant["organization_id"]),
            str(grant["organization_plugin_id"]),
            str(grant["plugin_version_id"]),
            grant["wheel_digest"],
        )
        == (organization, installation, version, digest)
    )
