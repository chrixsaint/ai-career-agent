"""Shared SQLModel metadata configuration."""

from sqlmodel import SQLModel

metadata = SQLModel.metadata

__all__ = ["SQLModel", "metadata"]
