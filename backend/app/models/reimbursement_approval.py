from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class ReimbursementApproval(Base):
    __tablename__ = "reimbursement_approvals"
    __table_args__ = (
        Index("ix_reimbursement_approvals_application_id", "application_id"),
        Index("ix_reimbursement_approvals_approver_id", "approver_id"),
        {"schema": "business"},
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    application_id: Mapped[int] = mapped_column(
        ForeignKey("business.reimbursement_applications.id"),
        nullable=False,
    )

    approver_id: Mapped[int] = mapped_column(
        ForeignKey("business.users.id"),
        nullable=False,
    )

    approval_level: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    result: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    comment: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    application: Mapped["ReimbursementApplication"] = relationship(
        "ReimbursementApplication",
        back_populates="approvals",
    )

    approver: Mapped["User"] = relationship("User")
