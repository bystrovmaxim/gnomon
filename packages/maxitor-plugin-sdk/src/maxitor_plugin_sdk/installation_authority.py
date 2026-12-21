"""One installation as selected when the core signed a plugin credential."""

from collections.abc import Mapping
from datetime import datetime
from typing import Self
from uuid import UUID

from pydantic import AwareDatetime, ConfigDict, Field

from aoa.action_machine.model.base_schema import BaseSchema


class InstallationAuthority(BaseSchema):
    """The original write authority, independent of the worker generation and token lifetime."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    organization_id: UUID = Field(description="Organization verified at issuance")
    installation_id: UUID = Field(description="Recipient installation in this organization")
    release: UUID = Field(description="Selected deployment of the recipient")
    enabled_since: AwareDatetime = Field(description="Start of its uninterrupted enabled period")

    @classmethod
    def from_claims(cls, claims: Mapping[str, object]) -> Self:
        """Read only the installation fields of a previously verified bearer."""
        fields = ("organization_id", "installation_id", "release", "enabled_since")
        values = {key: claims.get(key) for key in fields}
        if not all(isinstance(value, str) for value in values.values()):
            raise ValueError("incomplete installation authority")
        return cls(
            organization_id=UUID(str(values["organization_id"])),
            installation_id=UUID(str(values["installation_id"])),
            release=UUID(str(values["release"])),
            enabled_since=datetime.fromisoformat(str(values["enabled_since"])),
        )
