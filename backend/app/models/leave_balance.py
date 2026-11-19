from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class LeaveBalance(Base):
    __tablename__ = "leave_balances"
    __table_args__ = (
        UniqueConstraint(
            "employee_id",
            "year",
            name="uq_leave_balances_employee_year",
        ),
        CheckConstraint(
            "total_days >= 0",
            name="ck_leave_balances_total_days_non_negative",
        ),
        CheckConstraint(
            "used_days >= 0",
            name="ck_leave_balances_used_days_non_negative",
        ),
        CheckConstraint(
            "remaining_days >= 0",
            name="ck_leave_balances_remaining_days_non_negative",
        ),
        Index("ix_leave_balances_employee_id", "employee_id"),
        {"schema": "business"},
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    employee_id: Mapped[int] = mapped_column(
        ForeignKey("business.employees.id"),
        nullable=False,
    )

    year: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    total_days: Mapped[Decimal] = mapped_column(
        Numeric(5, 2),
        nullable=False,
    )

    used_days: Mapped[Decimal] = mapped_column(
        Numeric(5, 2),
        nullable=False,
    )

    remaining_days: Mapped[Decimal] = mapped_column(
        Numeric(5, 2),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    employee: Mapped["Employee"] = relationship("Employee")
