"""A reserved reference request failed validation before dispatch."""

from maxitor.core.errors import CoreRefusalError


class ReferenceRequestError(CoreRefusalError):
    status = 422
