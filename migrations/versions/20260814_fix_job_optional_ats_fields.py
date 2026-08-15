"""fix_job_optional_ats_fields

Revision ID: 9a3f762c72d5
Revises: 3d5ac8ee502d
Create Date: 2026-08-14 12:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "9a3f762c72d5"
down_revision = "3d5ac8ee502d"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "job",
        "remote_status",
        existing_type=sa.Boolean(),
        nullable=True,
    )
    op.alter_column(
        "job",
        "salary",
        existing_type=sa.Text(),
        nullable=True,
    )
    op.alter_column(
        "job",
        "date_posted",
        existing_type=sa.DateTime(timezone=True),
        nullable=True,
    )


def downgrade() -> None:
    op.alter_column(
        "job",
        "remote_status",
        existing_type=sa.Boolean(),
        nullable=False,
    )
    op.alter_column(
        "job",
        "salary",
        existing_type=sa.Text(),
        nullable=False,
    )
    op.alter_column(
        "job",
        "date_posted",
        existing_type=sa.DateTime(timezone=True),
        nullable=False,
    )
