"""Modelos de datos para la API REST del gateway."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


@dataclass
class Device:
    id: str
    name: str
    location: str
    registered_at: Optional[str]
    last_seen: Optional[str]
    is_active: bool

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "location": self.location,
            "registered_at": self.registered_at,
            "last_seen": self.last_seen,
            "is_active": bool(self.is_active),
        }

    @staticmethod
    def from_db_row(row: Dict[str, Any]) -> "Device":
        return Device(
            id=row["id"],
            name=row["name"],
            location=row.get("location") or "",
            registered_at=row.get("registered_at"),
            last_seen=row.get("last_seen"),
            is_active=bool(row.get("is_active", True)),
        )


@dataclass
class Reading:
    timestamp: str
    temperature: float
    humidity: float
    rssi: Optional[int]
    snr: Optional[float]
    seq: Optional[int]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "temperature": self.temperature,
            "humidity": self.humidity,
            "rssi": self.rssi,
            "snr": self.snr,
            "seq": self.seq,
        }

    @staticmethod
    def from_db_row(row: Dict[str, Any]) -> "Reading":
        return Reading(
            timestamp=row["timestamp"],
            temperature=row["temperature"],
            humidity=row["humidity"],
            rssi=row.get("rssi"),
            snr=row.get("snr"),
            seq=row.get("seq"),
        )


def minutes_ago(ts_str: Optional[str]) -> Optional[float]:
    """Calcula minutos transcurridos desde ts_str hasta ahora."""
    if not ts_str:
        return None
    try:
        ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        delta = datetime.now(timezone.utc) - ts
        return round(delta.total_seconds() / 60, 1)
    except (ValueError, TypeError):
        return None
