"""Endpoints Flask REST del gateway LoRaWAN."""
from __future__ import annotations

import asyncio
import logging
from typing import Any

from flask import Blueprint, Response, current_app, jsonify, render_template, request

from .models import Device, Reading, minutes_ago

logger = logging.getLogger(__name__)
bp = Blueprint("main", __name__)


def _db():
    return current_app.config["DB"]


def _run(coro):
    """Ejecuta una corutina aiosqlite desde contexto síncrono Flask."""
    loop = current_app.config["EVENT_LOOP"]
    return asyncio.run_coroutine_threadsafe(coro, loop).result(timeout=10)


# ── Vistas HTML ───────────────────────────────────────────────────────────────

@bp.route("/")
def index() -> str:
    return render_template("dashboard.html")


@bp.route("/charts")
def charts() -> str:
    return render_template("charts.html")


@bp.route("/history")
def history() -> str:
    return render_template("history.html")


@bp.route("/admin")
def admin() -> str:
    return render_template("admin.html")


# ── API REST ──────────────────────────────────────────────────────────────────

@bp.route("/api/nodes", methods=["GET"])
def get_nodes() -> Response:
    rows = _run(_db().get_all_devices())
    devices = [Device.from_db_row(r).to_dict() for r in rows]
    return jsonify(devices)


@bp.route("/api/nodes", methods=["POST"])
def create_node() -> Response:
    data = request.get_json(silent=True) or {}
    node_id = data.get("id", "").strip()
    name = data.get("name", "").strip()
    location = data.get("location", "").strip()
    if not node_id or not name:
        return jsonify({"error": "id y name son requeridos"}), 400
    _run(_db().register_device(node_id, name, location))
    return jsonify({"status": "ok", "id": node_id}), 201


@bp.route("/api/readings/<node_id>", methods=["GET"])
def get_readings(node_id: str) -> Response:
    from_ts = request.args.get("from")
    to_ts = request.args.get("to")
    try:
        limit = min(int(request.args.get("limit", 100)), 1000)
    except ValueError:
        limit = 100
    rows = _run(_db().get_readings(node_id, from_ts, to_ts, limit))
    return jsonify([Reading.from_db_row(r).to_dict() for r in rows])


@bp.route("/api/latest", methods=["GET"])
def get_latest() -> Response:
    rows = _run(_db().get_latest_per_node())
    result = []
    for r in rows:
        result.append({
            "node_id": r["node_id"],
            "name": r["name"],
            "last_seen": r["last_seen"],
            "temperature": r["temperature"],
            "humidity": r["humidity"],
            "rssi": r["rssi"],
            "minutes_ago": minutes_ago(r["last_seen"]),
        })
    return jsonify(result)


@bp.route("/api/stats/<node_id>", methods=["GET"])
def get_stats(node_id: str) -> Response:
    try:
        hours = int(request.args.get("hours", 24))
    except ValueError:
        hours = 24
    stats = _run(_db().get_stats(node_id, hours))
    if stats is None:
        return jsonify({"error": "No se encontraron datos"}), 404
    return jsonify(stats)


@bp.route("/api/export/<node_id>", methods=["GET"])
def export_csv(node_id: str) -> Response:
    from_ts = request.args.get("from")
    to_ts = request.args.get("to")
    csv_data = _run(_db().export_readings_csv(node_id, from_ts, to_ts))
    return Response(
        csv_data,
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={node_id}_readings.csv"},
    )


@bp.route("/api/nodes/<node_id>/active", methods=["PUT"])
def set_node_active(node_id: str) -> Response:
    data = request.get_json(silent=True) or {}
    active = bool(data.get("active", True))
    _run(_db().set_device_active(node_id, active))
    return jsonify({"status": "ok", "id": node_id, "active": active})
