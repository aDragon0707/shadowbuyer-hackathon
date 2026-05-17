from .base import BaseAgent


__all__ = [
    "AuditReviewer",
    "BaseAgent",
    "Coordinator",
    "ExtractionReviewer",
    "Worker",
]


def __getattr__(name: str):
    if name == "AuditReviewer":
        from .audit_reviewer import AuditReviewer

        return AuditReviewer
    if name == "Coordinator":
        from .coordinator import Coordinator

        return Coordinator
    if name == "ExtractionReviewer":
        from .extraction_reviewer import ExtractionReviewer

        return ExtractionReviewer
    if name == "Worker":
        from .worker import Worker

        return Worker
    raise AttributeError(name)
