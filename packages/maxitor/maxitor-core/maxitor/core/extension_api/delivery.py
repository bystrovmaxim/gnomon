"""Fixed private operations shared by the core and the events package."""

from collections.abc import Awaitable, Callable
from typing import Any

from maxitor.core.extension_api.binding import Bind
from maxitor.core.extension_api.end_period_params import EndPeriodParams
from maxitor.core.extension_api.end_period_result import EndPeriodResult
from maxitor.core.extension_api.inspect_status_params import InspectStatusParams
from maxitor.core.extension_api.inspect_status_result import InspectStatusResult
from maxitor.core.extension_api.pending_params import PendingParams
from maxitor.core.extension_api.pending_result import PendingResult
from maxitor.core.extension_api.skip_params import SkipParams
from maxitor.core.extension_api.skip_result import SkipResult
from maxitor.core.extension_api.target_params import TargetParams
from maxitor.core.extension_api.target_result import TargetResult
from maxitor.core.extension_api.writer_report_params import WriterReportParams
from maxitor.core.extension_api.writer_report_result import WriterReportResult

__all__ = [
    "DEPLOYMENT_LOCK",
    "LIFECYCLE_LOCK",
    "OPERATIONS",
    "EndPeriodParams",
    "EndPeriodResult",
    "PendingParams",
    "PendingResult",
    "SkipParams",
    "SkipResult",
    "TargetParams",
    "TargetResult",
    "event_operations",
]

# MAXI / EXTS, disjoint from the single bigint lock namespace.
DEPLOYMENT_LOCK = (0x4D415849, 0x45585453)
LIFECYCLE_LOCK = 0x45564E54

OPERATIONS = {
    "status": (InspectStatusParams, InspectStatusResult),
    "report": (WriterReportParams, WriterReportResult),
    "pending": (PendingParams, PendingResult),
    "reconcile": (EndPeriodParams, EndPeriodResult),
    "skip": (SkipParams, SkipResult),
}


def event_operations(
    *, pending: type, reconcile: type, skip: type, report: type, status: type, worker: Callable[..., Awaitable[None]]
) -> Callable[[Bind[Any, Any]], Bind[Any, Any]]:
    """Register the closed set of private delivery operations on the events package only."""

    def declare(bind: Bind[Any, Any]) -> Bind[Any, Any]:
        for name, operation in (
            ("status", status),
            ("report", report),
            ("pending", pending),
            ("reconcile", reconcile),
            ("skip", skip),
            ("worker", worker),
        ):
            vars(bind)[f"__maxitor_{name}_action__"] = operation
        return bind

    return declare
