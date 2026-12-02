"""Service exceptions mapped to the unified response codes."""

from __future__ import annotations


class ServiceError(Exception):
    """Base class for service-level errors."""


class ApiError(ServiceError):
    """Error returned to the caller as the unified JSON envelope."""

    def __init__(self, code: int, msg: str) -> None:
        super().__init__(msg)
        self.code = code
        self.msg = msg


class UnsupportedModelVersion(ServiceError):
    """Requested model version is not the one loaded by this service."""


class ImageNotFoundError(ServiceError):
    """Image path does not exist or is not a regular file."""


class ImageDecodeError(ServiceError):
    """Image exists but cannot be decoded."""


class InferenceError(ServiceError):
    """Model inference failed."""
