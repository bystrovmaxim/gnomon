# packages/maxitor/maxitor-core/maxitor/core/plugins/actions/extension_requirement_schema.py
"""Public compatibility on the organization plugin page."""

from typing import Literal

from pydantic import Field

from aoa.action_machine.model.base_schema import BaseSchema


class ExtensionRequirementSchema(BaseSchema):
    """The exact requirement and the active release visible to an organization administrator."""

    extension: str = Field(description="Required core extension")
    version: str = Field(description="Version range from the plugin passport")
    installed_version: str | None = Field(description="Active version or null when missing")
    status: Literal["compatible", "extension_missing", "extension_range"] = Field(
        description="Result for the active version"
    )
