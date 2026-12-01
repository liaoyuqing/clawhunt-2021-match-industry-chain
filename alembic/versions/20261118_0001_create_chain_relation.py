"""create chain_relation

Revision ID: 20261118_0001
Revises:
Create Date: 2026-11-18 08:00:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261118_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chain_relation",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("org_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("site_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("created_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("upstream_node", sa.String(length=64), nullable=False),
        sa.Column("downstream_node", sa.String(length=64), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False, server_default=sa.text("'csv_import'")),
        sa.Column("note", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("upstream_node <> downstream_node", name="ck_chain_relation_no_self_loop"),
        sa.CheckConstraint(
            "length(trim(upstream_node)) > 0 AND length(trim(downstream_node)) > 0",
            name="ck_chain_relation_nodes_not_blank",
        ),
    )
    op.create_index("ix_chain_relation_org_id", "chain_relation", ["org_id"])
    op.create_index("ix_chain_relation_site_id", "chain_relation", ["site_id"])
    op.create_index(
        "ux_chain_relation_edge",
        "chain_relation",
        ["org_id", "site_id", "upstream_node", "downstream_node"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("ux_chain_relation_edge", table_name="chain_relation")
    op.drop_index("ix_chain_relation_site_id", table_name="chain_relation")
    op.drop_index("ix_chain_relation_org_id", table_name="chain_relation")
    op.drop_table("chain_relation")
