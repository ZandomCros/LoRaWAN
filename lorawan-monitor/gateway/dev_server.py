"""
Servidor de desarrollo local — corre Flask + SQLite sin hardware LoRa.
Usar en conjunto con tools/simulate_node.py para probar el dashboard.

Uso:
    python gateway/dev_server.py
    # En otra terminal:
    python tools/simulate_node.py --gateway-db dev_gateway.db --interval 5
"""
from __future__ import annotations

import asyncio
import logging
import os
import sys
import threading

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from database import Database
from api import create_app

DB_PATH = os.path.join(os.path.dirname(__file__), "dev_gateway.db")
HOST = "127.0.0.1"
PORT = 5000

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


async def setup_db(db: Database) -> None:
    await db.connect()
    await db.register_device("GATEWAY_01", "Gateway – RPi 4", "Concentrador LoRaWAN")
    await db.register_device("NODE_01", "Nodo – RPi Zero 2W", "Sensor DHT22 – Área de producción")
    logger.info("DB lista en %s", DB_PATH)


def run_flask(app, host: str, port: int) -> None:
    app.run(host=host, port=port, debug=False, use_reloader=False)


def main() -> None:
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    db = Database(DB_PATH)
    loop.run_until_complete(setup_db(db))

    app = create_app(db=db, event_loop=loop)
    app.config["TESTING"] = False

    logger.info("Dashboard disponible en http://%s:%d", HOST, PORT)
    logger.info("Para generar datos: python tools/simulate_node.py --gateway-db %s", DB_PATH)

    # Correr Flask en hilo para dejar el event loop libre para aiosqlite
    flask_thread = threading.Thread(
        target=run_flask, args=(app, HOST, PORT), daemon=True
    )
    flask_thread.start()

    try:
        loop.run_forever()
    except KeyboardInterrupt:
        logger.info("Servidor detenido.")
    finally:
        loop.run_until_complete(db.close())
        loop.close()


if __name__ == "__main__":
    main()