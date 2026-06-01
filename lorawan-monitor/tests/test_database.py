"""Tests de la capa de persistencia (SQLite en memoria)."""
import asyncio
import pytest
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from gateway.database import Database


@pytest.fixture
async def db(tmp_path):
    """Base de datos temporal en directorio tmp."""
    db_path = str(tmp_path / "test.db")
    database = Database(db_path)
    await database.connect()
    yield database
    await database.close()


@pytest.mark.asyncio
class TestDevices:
    async def test_register_device(self, db):
        await db.register_device("NODE_01", "Sensor A", "Planta 1")
        devices = await db.get_all_devices()
        assert any(d["id"] == "NODE_01" for d in devices)

    async def test_register_upsert(self, db):
        await db.register_device("NODE_01", "Nombre Inicial", "")
        await db.register_device("NODE_01", "Nombre Actualizado", "Zona B")
        devices = await db.get_all_devices()
        node = next(d for d in devices if d["id"] == "NODE_01")
        assert node["name"] == "Nombre Actualizado"
        assert node["location"] == "Zona B"

    async def test_update_last_seen(self, db):
        ts = "2026-04-15T14:32:07.123456"
        await db.update_last_seen("NODE_01", ts)
        devices = await db.get_all_devices()
        node = next(d for d in devices if d["id"] == "NODE_01")
        assert node["last_seen"] == ts

    async def test_update_last_seen_auto_registers(self, db):
        await db.update_last_seen("NODE_NEW", "2026-01-01T00:00:00")
        devices = await db.get_all_devices()
        assert any(d["id"] == "NODE_NEW" for d in devices)

    async def test_set_device_inactive(self, db):
        await db.register_device("NODE_01", "Test", "")
        await db.set_device_active("NODE_01", False)
        devices = await db.get_all_devices()
        node = next(d for d in devices if d["id"] == "NODE_01")
        assert not node["is_active"]


@pytest.mark.asyncio
class TestReadings:
    async def test_insert_and_retrieve(self, db):
        await db.update_last_seen("NODE_01", "2026-04-15T14:32:07")
        await db.insert_reading("NODE_01", "2026-04-15T14:32:07", 24.5, 65.3, -75, 8.5, 1)
        rows = await db.get_readings("NODE_01")
        assert len(rows) == 1
        assert rows[0]["temperature"] == 24.5

    async def test_get_readings_limit(self, db):
        await db.update_last_seen("NODE_01", "2026-04-15T14:32:07")
        for i in range(10):
            await db.insert_reading("NODE_01", f"2026-04-15T14:32:{i:02d}", 24.0, 60.0, -70, 7.0, i)
        rows = await db.get_readings("NODE_01", limit=5)
        assert len(rows) == 5

    async def test_get_latest_per_node(self, db):
        await db.update_last_seen("NODE_01", "2026-04-15T14:32:07")
        await db.insert_reading("NODE_01", "2026-04-15T14:32:07", 24.5, 65.3, -75, 8.5, 1)
        rows = await db.get_latest_per_node()
        assert any(r["node_id"] == "NODE_01" for r in rows)

    async def test_get_stats(self, db):
        await db.update_last_seen("NODE_01", "2026-04-15T00:00:00")
        for i in range(5):
            await db.insert_reading(
                "NODE_01", f"2026-04-15T0{i}:00:00",
                20.0 + i, 60.0 + i, -70 - i, 8.0, i
            )
        stats = await db.get_stats("NODE_01", hours=24)
        assert stats is not None
        assert stats["temp_min"] <= stats["temp_max"]

    async def test_export_csv(self, db):
        await db.update_last_seen("NODE_01", "2026-04-15T14:32:07")
        await db.insert_reading("NODE_01", "2026-04-15T14:32:07", 24.5, 65.3, -75, 8.5, 1)
        csv = await db.export_readings_csv("NODE_01")
        assert "timestamp" in csv
        assert "24.5" in csv
