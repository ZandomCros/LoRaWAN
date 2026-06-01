"""
Visor de base de datos por consola.
Muestra nodos registrados, últimas lecturas y estadísticas.

Uso:
    python db_viewer.py --db /var/lib/lorawan/gateway.db
    python db_viewer.py --db ../gateway/gateway.db --node NODE_01 --last 20
"""
from __future__ import annotations

import argparse
import asyncio
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from gateway.database import Database


def _fmt_row(row: dict, keys: list[str], widths: list[int]) -> str:
    parts = []
    for k, w in zip(keys, widths):
        val = str(row.get(k) or "—")
        parts.append(val[:w].ljust(w))
    return "  ".join(parts)


def _header(keys: list[str], widths: list[int]) -> str:
    return "  ".join(k[:w].ljust(w) for k, w in zip(keys, widths))


async def view(db_path: str, node_id: str | None, last: int) -> None:
    db = Database(db_path)
    await db.connect()

    print("\n═══ NODOS REGISTRADOS ═══")
    devices = await db.get_all_devices()
    keys   = ["id", "name", "location", "last_seen", "is_active"]
    widths = [12, 22, 20, 26, 8]
    print(_header(keys, widths))
    print("─" * (sum(widths) + 2 * (len(keys) - 1)))
    for d in devices:
        print(_fmt_row(d, keys, widths))

    target_nodes = [node_id] if node_id else [d["id"] for d in devices]
    for nid in target_nodes:
        print(f"\n═══ ÚLTIMAS {last} LECTURAS – {nid} ═══")
        rows = await db.get_readings(nid, limit=last)
        if not rows:
            print("  Sin datos.")
            continue
        rkeys  = ["timestamp", "temperature", "humidity", "rssi", "snr", "seq"]
        rwidths = [26, 11, 9, 7, 7, 6]
        print(_header(rkeys, rwidths))
        print("─" * (sum(rwidths) + 2 * (len(rkeys) - 1)))
        for r in rows:
            print(_fmt_row(r, rkeys, rwidths))

        stats = await db.get_stats(nid, hours=24)
        if stats:
            print(f"\n  Stats 24h → temp: {stats['temp_min']:.1f}–{stats['temp_max']:.1f}°C "
                  f"avg={stats['temp_avg']:.1f} | hum: {stats['hum_min']:.1f}–{stats['hum_max']:.1f}%"
                  f" | paquetes: {stats['total_packets']}")

    await db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Visor de DB LoRaWAN por consola")
    parser.add_argument("--db",   default="/var/lib/lorawan/gateway.db", help="Ruta a la DB")
    parser.add_argument("--node", default=None,  help="Filtrar por node_id específico")
    parser.add_argument("--last", type=int, default=10, help="Número de lecturas a mostrar")
    args = parser.parse_args()

    asyncio.run(view(args.db, args.node, args.last))


if __name__ == "__main__":
    main()
