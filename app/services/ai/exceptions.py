"""Unified exception hierarchy for provider-independent AI services."""

from __future__ import annotations


class AIError(Exception):
    """Base exception type for AI abstraction errors."""


class AIConfigurationError(AIError):
    """Raised when provider configuration is invalid or incomplete."""


class AIInferenceError(AIError):
    """Raised when text or structured generation fails."""


class AIRateLimitError(AIError):
    """Raised when a provider reports a rate-limiting condition."""


class AIValidationError(AIError):
    """Raised when structured model validation fails."""
