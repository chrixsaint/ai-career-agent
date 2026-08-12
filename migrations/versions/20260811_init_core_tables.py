"""init_core_tables

Revision ID: d0754dce2e2b
Revises:
Create Date: 2026-08-11 19:28:20.324619

"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "d0754dce2e2b"
down_revision = None

source_type_enum = sa.Enum(
    "public_api",
    "career_page",
    "web_scraper",
    name="source_type",
)
job_status_enum = sa.Enum(
    "discovered",
    "saved",
    "applied",
    "rejected",
    "expired",
    name="job_status",
)
employment_type_enum = sa.Enum(
    "full_time",
    "part_time",
    "contract",
    "internship",
    "other",
    name="employment_type",
)
experience_level_enum = sa.Enum(
    "entry",
    "mid",
    "senior",
    "lead",
    "executive",
    name="experience_level",
)


def upgrade() -> None:
    bind = op.get_bind()
    source_type_enum.create(bind, checkfirst=True)
    job_status_enum.create(bind, checkfirst=True)
    employment_type_enum.create(bind, checkfirst=True)
    experience_level_enum.create(bind, checkfirst=True)

    op.create_table(
        "company",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
            primary_key=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("industry", sa.Text(), nullable=True),
        sa.Column("website", sa.Text(), nullable=True),
        sa.Column("headquarters", sa.Text(), nullable=True),
        sa.Column("careers_url", sa.Text(), nullable=True),
    )

    op.create_table(
        "job_source",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
            primary_key=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column(
            "type",
            postgresql.ENUM(
                "public_api",
                "career_page",
                "web_scraper",
                name="source_type",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("base_url", sa.Text(), nullable=True),
        sa.Column(
            "collection_config",
            postgresql.JSONB(),
            nullable=True,
        ),
        sa.UniqueConstraint("name", name="uq_job_source_name"),
    )

    op.create_table(
        "job",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
            primary_key=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fingerprint", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("location", sa.Text(), nullable=False),
        sa.Column("remote_status", sa.Boolean(), nullable=False),
        sa.Column("salary", sa.Text(), nullable=False),
        sa.Column("date_posted", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deadline", sa.DateTime(timezone=True), nullable=True),
        sa.Column("job_url", sa.Text(), nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM(
                "discovered",
                "saved",
                "applied",
                "rejected",
                "expired",
                name="job_status",
                create_type=False,
            ),
            nullable=False,
            server_default=sa.text("'discovered'"),
        ),
        sa.Column(
            "employment_type",
            postgresql.ENUM(
                "full_time",
                "part_time",
                "contract",
                "internship",
                "other",
                name="employment_type",
                create_type=False,
            ),
            nullable=True,
        ),
        sa.Column(
            "experience_level",
            postgresql.ENUM(
                "entry",
                "mid",
                "senior",
                "lead",
                "executive",
                name="experience_level",
                create_type=False,
            ),
            nullable=True,
        ),
        sa.Column(
            "company_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "source_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
    )

    op.create_index("ix_job_fingerprint", "job", ["fingerprint"], unique=True)
    op.create_index("ix_job_date_posted", "job", ["date_posted"])
    op.create_index("ix_job_status", "job", ["status"])
    op.create_index("ix_job_company_id", "job", ["company_id"])
    op.create_index("ix_job_source_id", "job", ["source_id"])

    op.create_foreign_key(
        "fk_job_company_id",
        "job",
        "company",
        ["company_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_job_source_id",
        "job",
        "job_source",
        ["source_id"],
        ["id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    bind = op.get_bind()
    op.drop_table("job")
    op.drop_table("company")
    op.drop_table("job_source")

    source_type_enum.drop(bind, checkfirst=True)
    job_status_enum.drop(bind, checkfirst=True)
    employment_type_enum.drop(bind, checkfirst=True)
    experience_level_enum.drop(bind, checkfirst=True)
