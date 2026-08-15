"""add_ashby_job_source

Revision ID: f2c5d1a8e6b4
Revises: c4b8f9a1d2e3
Create Date: 2026-08-15 00:00:00.000000

"""

import json

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "f2c5d1a8e6b4"
down_revision = "c4b8f9a1d2e3"
branch_labels = None
depends_on = None

ASHBY_JOB_SOURCE_ID = "8e3d4cb6-6e6e-4b0b-8a30-2d50b2a4cc1a"


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(
        sa.text(
            """
            INSERT INTO job_source (
                id,
                created_at,
                updated_at,
                name,
                type,
                collection_config
            )
            SELECT
                :id,
                NOW(),
                NOW(),
                :name,
                :type,
                CAST(:collection_config AS JSONB)
            WHERE NOT EXISTS (
                SELECT 1
                FROM job_source
                WHERE id = :id OR name = :name
            );
            """
        ),
        {
            "id": ASHBY_JOB_SOURCE_ID,
            "name": "ashby",
            "type": "public_api",
            "collection_config": json.dumps(
                {
                    "board_names": [
                        "uipath",
                        "alchemy",
                        "masabi",
                        "ashby",
                        "gradera",
                    ],
                    "include_compensation": True,
                },
                separators=(",", ":"),
            ),
        },
    )


def downgrade() -> None:
    bind = op.get_bind()
    bind.execute(
        sa.text("DELETE FROM job_source WHERE id = :id;"),
        {"id": ASHBY_JOB_SOURCE_ID},
    )
