
from datetime import date, datetime

from sqlalchemy import String, ForeignKey, Date, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base



class Employee(Base):
    __tablename__ = "employees"
    __table_args__ = {"schema": "business"}

    id: Mapped[int] = mapped_column(
        primary_key=True
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey("business.users.id"),
        nullable=False,
        unique=True
    )

    employee_no: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        unique=True
    )

    name: Mapped[str] = mapped_column(
        String(50),
        nullable=False
    )

    department_id: Mapped[int] = mapped_column(
        ForeignKey("business.departments.id"),
        nullable=False
    )

    position: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True
    )

    hire_date: Mapped[date | None] = mapped_column(
        Date,
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )
    department: Mapped["Department"] = relationship(
        "Department",
        back_populates="employees"
    )