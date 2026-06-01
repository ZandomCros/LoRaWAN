"""
Daemon del gateway LoRaWAN.
Ejecuta en paralelo:
  - Receptor LoRa (asyncio)
  - Servidor Flask en hilo separado (con event loop compartido para DB)
"""
from __future__ import annotations

import asyncio
import logging
import logging.handlers
import signal
import sys
import os
import threading

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import config
from database import Database
from lora_receiver import LoRaReceiver

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from node.lora_driver import LoRaDriver  # reutiliza el mismo driver


def _setup_logging() -> None:
    level = getattr(logging, config.LOG_LEVEL.upper(), logging.INFO)
    fmt = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stdout)]
    try:
        fh = logging.handlers.RotatingFileHandler(
            config.LOG_FILE,
            maxBytes=config.LOG_MAX_BYTES,
            backupCount=config.LOG_BACKUP_COUNT,
        )
        handlers.append(fh)
    except OSError:
        pass
    logging.basicConfig(level=level, format=fmt, handlers=handlers)


logger = logging.getLogger(__name__)


def _run_flask(app, host: str, port: int) -> None:
    """Corre Flask en un hilo dedicado (no bloquea el event loop asyncio)."""
    app.run(host=host, port=port, debug=False, use_reloader=False)


async def main() -> None:
    _setup_logging()
    logger.info("Iniciando gateway LoRaWAN")

    os.makedirs(os.path.dirname(config.DB_PATH), exist_ok=True)

    db = Database(config.DB_PATH)
    await db.connect()

    lora = LoRaDriver(
        spi_bus=config.SPI_BUS,
        spi_device=config.SPI_DEVICE,
        pin_nss=config.LORA_PIN_NSS,
        pin_reset=config.LORA_PIN_RESET,
        pin_dio0=config.LORA_PIN_DIO0,
        frequency=config.LORA_FREQUENCY,
        sf=config.LORA_SF,
        bw=config.LORA_BW,
        cr=config.LORA_CR,
        tx_power=config.LORA_TX_POWER,
        preamble=config.LORA_PREAMBLE,
    )

    try:
        await lora.initialize()
    except Exception as exc:
        logger.critical("Fallo inicialización LoRa: %s", exc)
        await db.close()
        sys.exit(1)

    loop = asyncio.get_event_loop()

    from api import create_app
    flask_app = create_app(db=db, event_loop=loop, config=config)
    flask_thread = threading.Thread(
        target=_run_flask,
        args=(flask_app, config.FLASK_HOST, config.FLASK_PORT),
        daemon=True,
    )
    flask_thread.start()
    logger.info("Flask escuchando en %s:%d", config.FLASK_HOST, config.FLASK_PORT)

    receiver = LoRaReceiver(lora_driver=lora, db=db)
    shutdown_event = asyncio.Event()

    def _signal_handler() -> None:
        logger.info("Señal recibida, apagando gateway...")
        receiver.stop()
        shutdown_event.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, _signal_handler)

    await receiver.start_listening()
    await db.close()
    lora.close()
    logger.info("Gateway apagado limpiamente.")


if __name__ == "__main__":
    asyncio.run(main())
