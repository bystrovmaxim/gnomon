"""A member's choice of an existing owner object for one slot."""

from pydantic import Field

from maxitor_plugin_sdk.references.reference_edit import ReferenceEdit
from maxitor_plugin_sdk.references.reference_object import ReferenceObject


class ReferenceSelection(ReferenceEdit):
    owner: str = Field(min_length=1, max_length=255, description="Declared owner passport ID")
    target: ReferenceObject = Field(description="Selected public key and exact lifetime")
