"""SQLAlchemy models for the chain_relation table."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Index, String, Uuid, func, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class UUIDPrimaryKeyMixin:
    """Every business table uses a UUID primary key."""

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )


class OrgScopeMixin:
    """Multi tenant columns required by the platform conventions."""

    org_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    site_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), default=None)


class AuditMixin:
    """created_at / updated_at / deleted_at (soft delete)."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)


class ChainRelation(UUIDPrimaryKeyMixin, OrgScopeMixin, AuditMixin, Base):
    """Directed edge between two S2-TAX industry chain nodes.

    upstream_node is the supplier side, downstream_node is the customer side.
    A stored row means: upstream_node is upstream of downstream_node.
    """

    __tablename__ = 'chain_relation'

    upstream_node: Mapped[str] = mapped_column(String(64), nullable=False)
    downstream_node: Mapped[str] = mapped_column(String(64), nullable=False)
    source: Mapped[str] = mapped_column(
        String(32), nullable=False, server_default=text("'csv_import'")
    )
    note: Mapped[str | None] = mapped_column(String(255), default=None)

    __table_args__ = (
        CheckConstraint(
            'upstream_node <> downstream_node',
            name='ck_chain_relation_no_self_loop',
        ),
        CheckConstraint(
            'length(trim(upstream_node)) > 0 AND length(trim(downstream_node)) > 0',
            name='ck_chain_relation_nodes_not_blank',
        ),
        Index(
            'ux_chain_relation_edge',
            'org_id',
            'site_id',
            'upstream_node',
            'downstream_node',
            unique=True,
            postgresql_where=text('deleted_at IS NULL'),
            sqlite_where=text('deleted_at IS NULL'),
        ),
    )

    def __repr__(self) -> str:
        return 'ChainRelation(%s -> %s)' % (self.upstream_node, self.downstream_node)

