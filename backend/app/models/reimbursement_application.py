from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class ReimbursementApplication(Base):
    __tablename__ = "reimbursement_applications"
    __table_args__ = (
        CheckConstraint(
            "amount > 0",
            name="ck_reimbursement_applications_amount_positive",
        ),
        Index("ix_reimbursement_applications_employee_id", "employee_id"),
        Index("ix_reimbursement_applications_status", "status"),
        {"schema": "business"},
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    employee_id: Mapped[int] = mapped_column(
        ForeignKey("business.employees.id"),
        nullable=False,
    )

    reimbursement_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    amount: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="pending",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    employee: Mapped["Employee"] = relationship("Employee")

    approvals: Mapped[list["ReimbursementApproval"]] = relationship(
        "ReimbursementApproval",
        back_populates="application",
        cascade="all, delete-orphan",
    )
