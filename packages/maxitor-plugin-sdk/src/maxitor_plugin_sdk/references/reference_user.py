"""An authenticated action principal with the verified route and business input."""

from aoa.action_machine.context import UserInfo
from maxitor_plugin_sdk.installation_authority import InstallationAuthority
from maxitor_plugin_sdk.references.reference_request import ReferenceInput
from maxitor_plugin_sdk.references.verified_reference_scope import VerifiedReferenceScope


class ReferenceUser(UserInfo):
    installation: InstallationAuthority | None = None
    organization: str
    reference_scope: VerifiedReferenceScope
    reference_input: ReferenceInput | None = None
