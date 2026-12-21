"""Write admission shared by managed plugin deployments."""

from aoa.action_machine.domain import BaseDomain


class InstallationWritesDomain(BaseDomain):
    name = "installation_writes"
    description = "Write authority of the current organization installation"
    events = ()
