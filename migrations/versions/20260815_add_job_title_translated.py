"""add_job_title_translated

Revision ID: c4b8f9a1d2e3
Revises: 9a3f762c72d5
Create Date: 2026-08-15 00:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "c4b8f9a1d2e3"
down_revision = "9a3f762c72d5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("job", sa.Column("title_translated", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("job", "title_translated")
