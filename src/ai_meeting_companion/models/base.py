from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import JSON, Uuid
from sqlalchemy.engine import Dialect
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import DateTime, TypeDecorator

from ai_meeting_companion.records import utcnow

# Column types that work on SQLite and PostgreSQL. On Postgres they create the same columns as before
# (uuid, jsonb, timestamptz), so an existing Postgres database keeps working unchanged.
JsonDoc = JSON().with_variant(JSONB(), "postgresql")


class UtcDateTime(TypeDecorator[datetime]):
    """timestamptz on Postgres. SQLite has no time zones, so values are stored as UTC and read back as UTC."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is not None and value.tzinfo is not None:
            value = value.astimezone(timezone.utc)
        return value

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is not None and value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value


class Base(DeclarativeBase):
    pass


# Ids and timestamps are made in Python, not by the database (SQLite has no gen_random_uuid()/now()).
def uuid_pk() -> Mapped[UUID]:
    return mapped_column(Uuid, primary_key=True, default=uuid4)


def uuid_column(*args: Any, **kwargs: Any) -> Mapped[Any]:
    return mapped_column(Uuid, *args, **kwargs)


def timestamp() -> Mapped[datetime]:
    return mapped_column(UtcDateTime, nullable=False, default=utcnow)


def json_column() -> Mapped[dict[str, Any]]:
    return mapped_column("metadata", JsonDoc, nullable=False, default=dict, server_default="{}")
