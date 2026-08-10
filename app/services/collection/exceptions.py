"""Collection subsystem exception types."""

from __future__ import annotations


class CollectionError(Exception):
    """Base exception for collection subsystem failures."""


class CollectionConfigurationError(CollectionError):
    """Raised when required collector configuration is missing or invalid."""


class CollectionRequestError(CollectionError):
    """Raised when an outbound collector request fails."""


class CollectionResponseError(CollectionError):
    """Raised when an API response payload is malformed or unsupported."""
