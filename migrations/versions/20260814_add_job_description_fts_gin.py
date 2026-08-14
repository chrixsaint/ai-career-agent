"""add_job_description_fts_gin

Revision ID: 3d5ac8ee502d
Revises: f71af9fd1199
Create Date: 2026-08-14 00:00:00.000000

"""

from alembic import op

# revision identifiers, used by Alembic.
revision = "3d5ac8ee502d"
down_revision = "f71af9fd1199"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "CREATE INDEX ix_job_description_fts "
        "ON job USING gin (to_tsvector('english', description));"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_job_description_fts;")
