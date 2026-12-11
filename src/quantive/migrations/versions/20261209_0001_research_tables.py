"""Research tables.

Revision ID: 0001_research
Revises:
Create Date: 2026-12-09

"""

from alembic import op

from quantive.tables import SQLModel

revision = "0001_research"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    SQLModel.metadata.create_all(op.get_bind(), checkfirst=True)
    op.execute("DROP TABLE IF EXISTS local_state")


def downgrade() -> None:
    SQLModel.metadata.drop_all(op.get_bind())
