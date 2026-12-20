"""Inspection did not produce trustworthy evidence."""

from maxitor.core.errors import CoreRefusalError


class ReferenceUnavailableError(CoreRefusalError):
    status = 503
