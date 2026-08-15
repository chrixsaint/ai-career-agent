"""Company persistence model."""

from sqlalchemy import Text
from sqlmodel import Field, Relationship

from .base import IDMixin, TimestampMixin
from .job import Job


class Company(IDMixin, TimestampMixin, table=True):
    """Organization offering jobs."""

    __tablename__ = "company"

    name: str = Field(nullable=False, sa_type=Text)
    industry: str | None = Field(default=None, nullable=True, sa_type=Text)
    website: str | None = Field(default=None, nullable=True, sa_type=Text)
    headquarters: str | None = Field(default=None, nullable=True, sa_type=Text)
    careers_url: str | None = Field(default=None, nullable=True, sa_type=Text)

    jobs: list[Job] = Relationship(
        back_populates="company",
        sa_relationship_kwargs={
            "lazy": "selectin",
            "uselist": True,
        },
    )
