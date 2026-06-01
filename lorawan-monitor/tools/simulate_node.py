"""
Simulador de nodo LoRaWAN para desarrollo sin hardware.
Inserta paquetes directamente en la DB del gateway con datos realistas.

Uso:
    python simulate_node.py --node-id NODE_01 --interval 5 --duration 60 --gateway-db ../gateway/gateway.db
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import math
import random
import sys
import os
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from shared.protocol import LoRaPacket, MAX_SEQ

logger = logging.getLogger(__name__)


def _realistic_temp(t: float, base: float = 27.0) -> float:
    """Temperatura con variación sinusoidal + ruido gaussiano."""
    return round(base + 5 * math.sin(t / 120) + random.gauss(0, 0.3), 1)


def _realistic_hum(t: float, base: float = 60.0) -> float:
    """Humedad con variación lenta + ruido."""
    return round(max(20.0, min(95.0, base + 10 * math.cos(t / 180) + random.gauss(0, 0.5))), 1)


async def simulate(
    node_id: str,
    interval: float,
    duration: float,
    db_path: str,
) -> None:
    import aiosqlite

    logger.info("Simulando nodo %s → DB %s", node_id, db_path)

    async with aiosqlite.connect(db_path) as conn:
        await conn.execute("PRAGMA journal_mode=WAL;")
        # Registrar el nodo si no existe
        await conn.execute(
            "INSERT OR IGNORE INTO devices (id, name, location) VALUES (?, ?, ?)",
            (node_id, f"Simulador {node_id}", "Entorno de desarrollo"),
        )
        await conn.commit()

        seq = 0
        t0 = asyncio.get_event_loop().time()
        elapsed = 0.0

        while duration <= 0 or elapsed < duration:
            ts = datetime.now(timezone.utc).isoformat()
            temp = _realistic_temp(elapsed)
            hum  = _realistic_hum(elapsed)
            rssi = random.randint(-100, -45)
            snr  = round(random.uniform(5.0, 12.0), 1)

            await conn.execute(
                """
                INSERT INTO readings (device_id, timestamp, temperature, humidity, rssi, snr, seq)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (node_id, ts, temp, hum, rssi, snr, seq),
            )
            await conn.execute(
                "UPDATE devices SET last_seen=? WHERE id=?", (ts, node_id)
            )
            await conn.commit()

            logger.info("[%s] seq=%d temp=%.1f°C hum=%.1f%% rssi=%d", node_id, seq, temp, hum, rssi)
            seq = (seq + 1) % (MAX_SEQ + 1)
            await asyncio.sleep(interval)
            elapsed = asyncio.get_event_loop().time() - t0

    logger.info("Simulación completada.")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    parser = argparse.ArgumentParser(description="Simulador de nodo LoRaWAN")
    parser.add_argument("--node-id",    default="NODE_SIM", help="ID del nodo simulado")
    parser.add_argument("--interval",   type=float, default=5.0, help="Intervalo entre muestras (s)")
    parser.add_argument("--duration",   type=float, default=0,   help="Duración total (s), 0=infinito")
    default_db = os.path.join(os.path.dirname(__file__), "..", "gateway", "dev_gateway.db")
    parser.add_argument("--gateway-db", default=default_db, help="Ruta a la DB del gateway")
    args = parser.parse_args()

    asyncio.run(simulate(args.node_id, args.interval, args.duration, args.gateway_db))


if __name__ == "__main__":
    main()
