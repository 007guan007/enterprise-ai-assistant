from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class UserRole(Base):
    __tablename__ = "user_roles"
    __table_args__ = {"schema": "business"}

    user_id: Mapped[int] = mapped_column(
        ForeignKey("business.users.id"),
        primary_key=True
    )

    role_id: Mapped[int] = mapped_column(
        ForeignKey("business.roles.id"),
        primary_key=True
    )