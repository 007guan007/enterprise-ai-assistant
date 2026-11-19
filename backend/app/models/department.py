from datetime import datetime

from sqlalchemy import String, ForeignKey, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base



class Department(Base):
    __tablename__ = "departments"
    __table_args__ = {"schema": "business"}

    id: Mapped[int] = mapped_column(
        primary_key=True
    )

    department_name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        unique=True
    )

    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("business.departments.id"),
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )
    employees: Mapped[list["Employee"]] = relationship(
        "Employee",
        back_populates="department"
    )