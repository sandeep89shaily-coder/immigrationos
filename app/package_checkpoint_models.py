"""Append-only internal package review receipts, not filing authorizations."""
from datetime import datetime
from uuid import UUID, uuid4
from sqlalchemy import DateTime, ForeignKey, ForeignKeyConstraint, Index, JSON, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column
from app.db import Base
from app.models import utcnow


class PackageReviewCheckpoint(Base):
    __tablename__ = "package_review_checkpoints"
    __table_args__ = (
        ForeignKeyConstraint(["org_id", "case_id", "package_id"],
            ["case_application_packages.org_id", "case_application_packages.case_id",
             "case_application_packages.id"], name="fk_package_checkpoint_case"),
        UniqueConstraint("org_id", "case_id", "package_id", "snapshot_sha256",
                         name="uq_package_checkpoint_snapshot"),
        Index("ix_package_checkpoint_case", "org_id", "case_id", "created_at"),
    )
    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("organizations.id"), nullable=False)
    case_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    package_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    snapshot_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_by_sub: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
