import uuid
from datetime import datetime

from sqlalchemy import DateTime, Uuid, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy models."""


class UUIDMixin:
    """Adds an application-generated UUID primary key to a model."""

    # Внутренний UUID однозначно идентифицирует запись и не зависит от внешних ID.
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )


class AutoincrementIDMixin:
    """Adds an auto-incrementing integer primary key to a model."""

    # Числовой ID подходит моделям, которым не требуется UUID.
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)


class TimestampMixin:
    """Tracks when a model was created and last updated."""

    # Время создания помогает определять, когда запись впервые появилась в базе.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Время обновления показывает момент последнего изменения полей записи.
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
