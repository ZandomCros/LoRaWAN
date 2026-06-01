"""
Entry point del nodo sensor LoRaWAN.
Tres corutinas concurrentes vía asyncio:
  1. task_dht22    — lee DHT22 cada SAMPLE_INTERVAL segundos
  2. task_lora_tx  — consume la Queue y transmite con reintentos
  3. task_modbus   — polling periódico al bus RS-485
"""
from __future__ import annotations

import asyncio
import logging
import logging.handlers
import signal
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import config
from dht22_reader import DHT22Reader
from lora_driver import LoRaDriver
from modbus_client import ModbusRTUClient
from packet import PacketBuilder

# ── Logging con rotación ──────────────────────────────────────────────────────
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

# ── Cola de datos DHT22 → TX ──────────────────────────────────────────────────
_dht_queue: asyncio.Queue = asyncio.Queue(maxsize=10)
_modbus_data: dict = {}
_shutdown_event = asyncio.Event()


async def task_dht22(reader: DHT22Reader) -> None:
    """Lectura periódica del DHT22 → encola datos."""
    while not _shutdown_event.is_set():
        try:
            temp, hum = await reader.read()
            logger.debug("DHT22: temp=%.1f°C hum=%.1f%%", temp, hum)
            if _dht_queue.full():
                _dht_queue.get_nowait()  # descartar la lectura más antigua
            await _dht_queue.put((temp, hum))
        except Exception as exc:
            logger.error("Error DHT22: %s", exc)
        await asyncio.sleep(config.SAMPLE_INTERVAL)


async def task_lora_tx(lora: LoRaDriver, builder: PacketBuilder) -> None:
    """Consume la Queue y transmite paquetes con retroceso exponencial."""
    while not _shutdown_event.is_set():
        try:
            temp, hum = await asyncio.wait_for(_dht_queue.get(), timeout=5.0)
        except asyncio.TimeoutError:
            continue

        modbus_snapshot = dict(_modbus_data) if _modbus_data else None
        pkt = builder.build(temp=temp, hum=hum, modbus=modbus_snapshot)
        payload = pkt.to_bytes()
        logger.info("TX paquete seq=%d len=%d bytes", pkt.seq, len(payload))

        success = False
        for attempt in range(1, config.MAX_TX_RETRIES + 1):
            try:
                success = await lora.send(payload)
            except Exception as exc:
                logger.error("Excepción TX (intento %d): %s", attempt, exc)
                success = False

            if success:
                logger.info("TX OK (intento %d)", attempt)
                break

            backoff = config.RETRY_BACKOFF_BASE ** attempt
            logger.warning("TX fallido (intento %d), reintentando en %.1fs", attempt, backoff)
            await asyncio.sleep(backoff)

        if not success:
            logger.error("TX falló después de %d intentos. Paquete descartado.", config.MAX_TX_RETRIES)


async def task_modbus(client: ModbusRTUClient) -> None:
    """Polling periódico al bus RS-485. Actualiza _modbus_data."""
    global _modbus_data

    MODBUS_DEVICES = [
        # (slave_id, registers_dict)
        # Ejemplo — ajustar a los dispositivos reales del sitio:
        # (1, {"voltage": (0x0000, 1, 0.1), "current": (0x0001, 1, 0.01)}),
    ]

    if not MODBUS_DEVICES:
        logger.info("Sin dispositivos Modbus configurados, tarea inactiva.")
        return

    try:
        await client.connect()
    except Exception as exc:
        logger.error("No se pudo conectar al bus Modbus: %s", exc)
        return

    while not _shutdown_event.is_set():
        for slave_id, registers in MODBUS_DEVICES:
            try:
                data = await client.poll_device(slave_id, registers)
                if data is not None:
                    _modbus_data.update({f"slave_{slave_id}": data})
                    logger.debug("Modbus slave %d OK: %s", slave_id, data)
            except Exception as exc:
                logger.error("Error Modbus slave %d: %s", slave_id, exc)

        await asyncio.sleep(config.MODBUS_POLL_INTERVAL)

    await client.disconnect()


async def main() -> None:
    _setup_logging()
    logger.info("Iniciando nodo LoRaWAN %s", config.NODE_ID)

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
        sys.exit(1)

    dht = DHT22Reader(gpio_pin=config.DHT22_PIN)
    modbus = ModbusRTUClient(
        port=config.MODBUS_PORT,
        baudrate=config.MODBUS_BAUDRATE,
        timeout=config.MODBUS_TIMEOUT,
    )
    builder = PacketBuilder(node_id=config.NODE_ID)

    loop = asyncio.get_event_loop()

    def _signal_handler() -> None:
        logger.info("Señal recibida, iniciando apagado limpio...")
        _shutdown_event.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, _signal_handler)

    await asyncio.gather(
        task_dht22(dht),
        task_lora_tx(lora, builder),
        task_modbus(modbus),
        return_exceptions=True,
    )

    lora.close()
    dht.close()
    logger.info("Nodo apagado.")


if __name__ == "__main__":
    asyncio.run(main())
