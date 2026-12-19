"""resource equipment extension

Revision ID: 0002_resource_equipment
Revises: 0001_initial
Create Date: 2026-12-20

"""
from alembic import op
import sqlalchemy as sa

revision = "0002_resource_equipment"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "resource_equipment",
        sa.Column(
            "resource_id",
            sa.Integer(),
            sa.ForeignKey("resources.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("equipment", sa.String(64), primary_key=True),
    )
    op.create_index(
        "ix_resource_equipment_equipment", "resource_equipment", ["equipment"]
    )


def downgrade() -> None:
    op.drop_index("ix_resource_equipment_equipment", table_name="resource_equipment")
    op.drop_table("resource_equipment")
