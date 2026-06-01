"""
Capa de persistencia SQLite con WAL mode + aiosqlite.
WAL mode es OBLIGATORIO para escrituras concurrentes bajo asyncio.
"""
from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime
from typing import Any, Dict, List, Optional

import aiosqlite

logger = logging.getLogger(__name__)

_DDL = """
CREATE TABLE IF NOT EXISTS devices (
    id           TEXT PRIMARY KEY,
    name         TEXT NOT NULL,
    location     TEXT,
    registered_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    last_seen    DATETIME,
    is_active    BOOLEAN DEFAULT 1
);

CREATE TABLE IF NOT EXISTS readings (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id   TEXT NOT NULL,
    timestamp   DATETIME NOT NULL,
    temperature REAL NOT NULL,
    humidity    REAL NOT NULL,
    rssi        INTEGER,
    snr         REAL,
    seq         INTEGER,
    FOREIGN KEY (device_id) REFERENCES devices(id)
);

CREATE INDEX IF NOT EXISTS idx_readings_device_time
    ON readings(device_id, timestamp DESC);
"""


class Database:
    def __init__(self, db_path: str) -> None:
        self._path = db_path
        self._conn: Optional[aiosqlite.Connection] = None

    async def connect(self) -> None:
        parent = os.path.dirname(os.path.abspath(self._path))
        os.makedirs(parent, exist_ok=True)
        self._conn = await aiosqlite.connect(self._path)
        self._conn.row_factory = aiosqlite.Row
        await self._conn.execute("PRAGMA journal_mode=WAL;")
        await self._conn.execute("PRAGMA foreign_keys=ON;")
        await self._conn.execute("PRAGMA synchronous=NORMAL;")
        await self._conn.executescript(_DDL)
        await self._conn.commit()
        logger.info("Base de datos abierta: %s (WAL)", self._path)

    async def close(self) -> None:
        if self._conn:
            await self._conn.close()
            self._conn = None

    # ── Dispositivos ──────────────────────────────────────────────────────────

    async def register_device(self, device_id: str, name: str, location: str = "") -> None:
        assert self._conn
        await self._conn.execute(
            """
            INSERT INTO devices (id, name, location)
            VALUES (?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET name=excluded.name, location=excluded.location
            """,
            (device_id, name, location),
        )
        await self._conn.commit()

    async def update_last_seen(self, device_id: str, ts: str) -> None:
        assert self._conn
        await self._conn.execute(
            "INSERT OR IGNORE INTO devices (id, name) VALUES (?, ?)",
            (device_id, device_id),
        )
        await self._conn.execute(
            "UPDATE devices SET last_seen=? WHERE id=?",
            (ts, device_id),
        )
        await self._conn.commit()

    async def get_all_devices(self) -> List[Dict[str, Any]]:
        assert self._conn
        async with self._conn.execute(
            "SELECT id, name, location, registered_at, last_seen, is_active FROM devices"
        ) as cur:
            return [dict(row) for row in await cur.fetchall()]

    async def set_device_active(self, device_id: str, active: bool) -> None:
        assert self._conn
        await self._conn.execute(
            "UPDATE devices SET is_active=? WHERE id=?",
            (int(active), device_id),
        )
        await self._conn.commit()

    # ── Lecturas ──────────────────────────────────────────────────────────────

    async def insert_reading(
        self,
        device_id: str,
        timestamp: str,
        temperature: float,
        humidity: float,
        rssi: int,
        snr: float,
        seq: int,
    ) -> None:
        assert self._conn
        await self._conn.execute(
            """
            INSERT INTO readings (device_id, timestamp, temperature, humidity, rssi, snr, seq)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (device_id, timestamp, temperature, humidity, rssi, snr, seq),
        )
        await self._conn.commit()

    async def get_readings(
        self,
        device_id: str,
        from_ts: Optional[str] = None,
        to_ts: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        assert self._conn
        query = "SELECT timestamp, temperature, humidity, rssi, snr, seq FROM readings WHERE device_id=?"
        params: list = [device_id]
        if from_ts:
            query += " AND timestamp >= ?"
            params.append(from_ts)
        if to_ts:
            query += " AND timestamp <= ?"
            params.append(to_ts)
        query += " ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)
        async with self._conn.execute(query, params) as cur:
            return [dict(row) for row in await cur.fetchall()]

    async def get_latest_per_node(self) -> List[Dict[str, Any]]:
        assert self._conn
        query = """
            SELECT d.id AS node_id, d.name, d.last_seen,
                   r.temperature, r.humidity, r.rssi
            FROM devices d
            LEFT JOIN readings r ON r.id = (
                SELECT id FROM readings
                WHERE device_id = d.id
                ORDER BY timestamp DESC LIMIT 1
            )
            WHERE d.is_active = 1
        """
        async with self._conn.execute(query) as cur:
            return [dict(row) for row in await cur.fetchall()]

    async def get_stats(
        self, device_id: str, hours: int = 24
    ) -> Optional[Dict[str, Any]]:
        assert self._conn
        query = """
            SELECT
                COUNT(*)    AS total_packets,
                MIN(temperature) AS temp_min,
                MAX(temperature) AS temp_max,
                AVG(temperature) AS temp_avg,
                MIN(humidity)    AS hum_min,
                MAX(humidity)    AS hum_max,
                AVG(humidity)    AS hum_avg,
                MIN(rssi)        AS rssi_min,
                MAX(rssi)        AS rssi_max,
                AVG(rssi)        AS rssi_avg
            FROM readings
            WHERE device_id = ?
              AND timestamp >= datetime('now', ? || ' hours')
        """
        async with self._conn.execute(query, (device_id, f"-{hours}")) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None

    async def export_readings_csv(
        self,
        device_id: str,
        from_ts: Optional[str] = None,
        to_ts: Optional[str] = None,
    ) -> str:
        """Genera CSV como string."""
        rows = await self.get_readings(device_id, from_ts, to_ts, limit=100_000)
        lines = ["timestamp,temperature,humidity,rssi,snr,seq"]
        for r in rows:
            lines.append(
                f"{r['timestamp']},{r['temperature']},{r['humidity']},"
                f"{r['rssi']},{r['snr']},{r['seq']}"
            )
        return "\n".join(lines)
