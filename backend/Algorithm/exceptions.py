"""Shared errors for the matching pipeline."""


class MatchingError(Exception):
    """Base error for matching pipeline failures."""

    def __init__(self, message: str, *, status_code: int = 500) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class RequestNotFoundError(MatchingError):
    def __init__(self, service_request_id: str) -> None:
        super().__init__(
            f"Service request '{service_request_id}' was not found.",
            status_code=404,
        )
        self.service_request_id = service_request_id


class UnknownServiceTypeError(MatchingError):
    def __init__(self, service_type: str) -> None:
        super().__init__(
            f"Unknown service type '{service_type}'. "
            "It does not match an active service_taxonomy.slug.",
            status_code=400,
        )
        self.service_type = service_type
