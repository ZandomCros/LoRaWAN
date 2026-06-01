"""
Tests de la API REST Flask usando DB en memoria (tmp_path).
Mockea el event loop para que _run() funcione en el contexto de test.
"""
import asyncio
import json
import sys
import os
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from gateway.database import Database
from gateway.api import create_app


@pytest.fixture
def app(tmp_path):
    db_path = str(tmp_path / "test.db")
    loop = asyncio.new_event_loop()

    database = Database(db_path)
    loop.run_until_complete(database.connect())
    loop.run_until_complete(database.register_device("NODE_01", "Sensor A", "Planta 1"))
    loop.run_until_complete(
        database.insert_reading("NODE_01", "2026-04-15T14:32:07", 24.5, 65.3, -75, 8.5, 1)
    )
    loop.run_until_complete(database.update_last_seen("NODE_01", "2026-04-15T14:32:07"))

    flask_app = create_app(db=database, event_loop=loop)
    flask_app.config["TESTING"] = True
    yield flask_app

    loop.run_until_complete(database.close())
    loop.close()


@pytest.fixture
def client(app):
    return app.test_client()


class TestViews:
    def test_dashboard_returns_200(self, client):
        res = client.get("/")
        assert res.status_code == 200

    def test_charts_returns_200(self, client):
        res = client.get("/charts")
        assert res.status_code == 200

    def test_history_returns_200(self, client):
        res = client.get("/history")
        assert res.status_code == 200

    def test_admin_returns_200(self, client):
        res = client.get("/admin")
        assert res.status_code == 200


class TestApiNodes:
    def test_get_nodes(self, client):
        res = client.get("/api/nodes")
        assert res.status_code == 200
        data = json.loads(res.data)
        assert isinstance(data, list)
        assert any(n["id"] == "NODE_01" for n in data)

    def test_create_node(self, client):
        res = client.post(
            "/api/nodes",
            data=json.dumps({"id": "NODE_02", "name": "Sensor B", "location": "Planta 2"}),
            content_type="application/json",
        )
        assert res.status_code == 201
        data = json.loads(res.data)
        assert data["id"] == "NODE_02"

    def test_create_node_missing_name(self, client):
        res = client.post(
            "/api/nodes",
            data=json.dumps({"id": "NODE_X"}),
            content_type="application/json",
        )
        assert res.status_code == 400

    def test_set_node_inactive(self, client):
        res = client.put(
            "/api/nodes/NODE_01/active",
            data=json.dumps({"active": False}),
            content_type="application/json",
        )
        assert res.status_code == 200
        data = json.loads(res.data)
        assert data["active"] is False


class TestApiReadings:
    def test_get_readings(self, client):
        res = client.get("/api/readings/NODE_01")
        assert res.status_code == 200
        data = json.loads(res.data)
        assert isinstance(data, list)
        assert len(data) >= 1
        assert data[0]["temperature"] == 24.5

    def test_get_latest(self, client):
        res = client.get("/api/latest")
        assert res.status_code == 200
        data = json.loads(res.data)
        assert isinstance(data, list)

    def test_get_stats(self, client):
        res = client.get("/api/stats/NODE_01?hours=24")
        assert res.status_code == 200
        data = json.loads(res.data)
        assert "temp_min" in data

    def test_export_csv(self, client):
        res = client.get("/api/export/NODE_01")
        assert res.status_code == 200
        assert b"timestamp" in res.data
        assert b"24.5" in res.data
