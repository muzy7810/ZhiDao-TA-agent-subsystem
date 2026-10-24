from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.models import BigIntPK


class Notification(Base):
    __tablename__ = "notification"
    __table_args__ = (UniqueConstraint("sender_id", "request_key", name="uq_notification_request"),)
    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    team_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("team.id"), index=True)
    sender_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("user.id"))
    title: Mapped[str] = mapped_column(String(200))
    content: Mapped[str] = mapped_column(Text)
    request_key: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class NotificationRead(Base):
    __tablename__ = "notification_read"
    __table_args__ = (UniqueConstraint("notification_id", "user_id", name="uq_notification_recipient"),)
    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    notification_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("notification.id"), index=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("user.id"), index=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
