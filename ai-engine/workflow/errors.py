"""Workflow-level exceptions."""


class WorkflowError(Exception):
    """Base error for the request refinement workflow."""

    def __init__(self, message: str, *, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


class ClientStateError(WorkflowError):
    """Raised when client-supplied previous_response is invalid."""

    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=400)


class ValidationRetryExhausted(WorkflowError):
    """Raised when bounded retries cannot produce a valid agent response."""


class ApprovalCycleExhausted(WorkflowError):
    """Raised when schema approval cycles cannot resolve proposals."""


class SchemaRegistrationError(WorkflowError):
    """Raised when a schema write cannot be completed safely."""

    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=500)
