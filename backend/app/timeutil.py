from datetime import datetime, timezone
from typing import Optional


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(dt: datetime) -> datetime:
    """Always return an aware UTC datetime (older SQLModel versions hand back naive values)."""
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def iso(dt: Optional[datetime]) -> Optional[str]:
    """ISO string ending in Z so browsers parse it as UTC."""
    return as_utc(dt).isoformat().replace("+00:00", "Z") if dt else None


def parse_iso(s: str) -> datetime:
    return as_utc(datetime.fromisoformat(s.replace("Z", "+00:00")))
