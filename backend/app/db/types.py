"""Portable column types (SQLite today, PostgreSQL later).

| Concept            | SQLite storage                  | PostgreSQL storage |
|--------------------|---------------------------------|--------------------|
| UUID               | CHAR(32) hex (``sa.Uuid``)      | native ``uuid``    |
| UTC timestamp      | ISO text, re-attached to UTC    | ``timestamptz``    |
| JSON document      | JSON text (``sa.JSON``)         | ``jsonb``          |
| Money / decimal    | canonical decimal TEXT          | ``numeric(p, s)``  |
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import JSON, DateTime, Dialect, Numeric, String
from sqlalchemy.dialects import postgresql
from sqlalchemy.types import TypeDecorator, TypeEngine


def utcnow() -> datetime:
    return datetime.now(UTC)


class UTCDateTime(TypeDecorator[datetime]):
    """Timezone-aware UTC datetime on every backend.

    SQLite has no time-zone type, so values are normalised to UTC before storage and the
    UTC tzinfo is re-attached on load. Naive datetimes are rejected to avoid ambiguity.
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("naive datetimes are not allowed; use timezone-aware UTC values")
        value = value.astimezone(UTC)
        return value.replace(tzinfo=None) if dialect.name == "sqlite" else value

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class MoneyDecimal(TypeDecorator[Decimal]):
    """Exact decimal amounts: ``numeric(12, 2)`` on PostgreSQL, canonical text on SQLite.

    SQLite would otherwise store NUMERIC as binary floating point and lose exactness.
    """

    impl = Numeric(12, 2)
    cache_ok = True

    def __init__(self, precision: int = 12, scale: int = 2) -> None:
        super().__init__()
        self.precision = precision
        self.scale = scale
        self._quantum = Decimal(1).scaleb(-scale)

    def load_dialect_impl(self, dialect: Dialect) -> TypeEngine[Any]:
        if dialect.name == "sqlite":
            return dialect.type_descriptor(String(self.precision + 2))
        return dialect.type_descriptor(Numeric(self.precision, self.scale, asdecimal=True))

    def process_bind_param(self, value: Decimal | None, dialect: Dialect) -> Any:
        if value is None:
            return None
        if not isinstance(value, Decimal):
            raise TypeError("MoneyDecimal requires decimal.Decimal values")
        try:
            quantized = value.quantize(self._quantum)
        except InvalidOperation as exc:
            raise ValueError("decimal value out of range") from exc
        if len(quantized.as_tuple().digits) > self.precision:
            raise ValueError("decimal value exceeds configured precision")
        return format(quantized, "f") if dialect.name == "sqlite" else quantized

    def process_result_value(self, value: Any, dialect: Dialect) -> Decimal | None:
        if value is None:
            return None
        return Decimal(str(value)).quantize(self._quantum)


JSONDocument: TypeEngine[Any] = JSON().with_variant(postgresql.JSONB(), "postgresql")
"""JSON column that becomes ``jsonb`` on PostgreSQL."""
