"""The public fields Notes accepts from the core."""

from pydantic import BaseModel, ConfigDict


class InvitationFields(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    organization_id: str
    account_id: str
    invitation_id: str
    user_id: str
    is_admin: bool
