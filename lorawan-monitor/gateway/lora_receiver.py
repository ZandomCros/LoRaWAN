"""
Receptor LoRa continuo del gateway.
Valida paquetes, los registra en DB y actualiza last_seen del dispositivo.
"""
from __future__ import annotations

import asyncio
import logging
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from shared.protocol import LoRaPacket
from database import Database

logger = logging.getLogger(__name__)


class LoRaReceiver:
    def __init__(self, lora_driver, db: Database) -> None:
        self._lora = lora_driver
        self._db = db
        self._last_seq: dict[str, int] = {}
        self._running = False

    async def start_listening(self) -> None:
        self._running = True
        logger.info("Receptor LoRa iniciado, escuchando...")
        while self._running:
            try:
                payload = await self._lora.receive(timeout_ms=5000)
                if payload:
                    rssi = self._lora.get_last_rssi()
                    snr  = self._lora.get_last_snr()
                    await self.on_packet_received(payload, rssi, snr)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.error("Error en bucle RX: %s", exc)
                await asyncio.sleep(1)

    def stop(self) -> None:
        self._running = False

    async def on_packet_received(self, payload: bytes, rssi: int, snr: float) -> None:
        # Validación previa al parseo (paquete de 23 bytes que causó CRC error en pruebas)
        if not LoRaPacket.validate_bytes(payload):
            logger.warning(
                "Paquete inválido descartado: len=%d rssi=%d", len(payload), rssi
            )
            return

        try:
            pkt = LoRaPacket.from_bytes(payload)
        except (ValueError, Exception) as exc:
            logger.warning("Error parseando paquete: %s", exc)
            return

        # Detectar paquetes perdidos
        if pkt.node_id in self._last_seq:
            lost = pkt.detect_lost_packets(self._last_seq[pkt.node_id])
            if lost > 0:
                logger.warning("Paquetes perdidos nodo %s: %d", pkt.node_id, lost)
        self._last_seq[pkt.node_id] = pkt.seq

        logger.info(
            "RX nodo=%s seq=%d temp=%.1f hum=%.1f rssi=%d snr=%.1f",
            pkt.node_id, pkt.seq, pkt.temp, pkt.hum, rssi, snr,
        )

        try:
            await self._db.update_last_seen(pkt.node_id, pkt.ts)
            await self._db.insert_reading(
                device_id=pkt.node_id,
                timestamp=pkt.ts,
                temperature=pkt.temp,
                humidity=pkt.hum,
                rssi=rssi,
                snr=snr,
                seq=pkt.seq,
            )
        except Exception as exc:
            logger.error("Error guardando lectura en DB: %s", exc)
