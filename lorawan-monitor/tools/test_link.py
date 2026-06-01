"""
Herramienta de caracterización del enlace RF (replica Tabla 5.1 del artículo).

Modo TX (ejecutar en el nodo):
    python test_link.py --mode tx --count 5

Modo RX (ejecutar en el gateway):
    python test_link.py --mode rx --count 5 --output resultados.csv
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import logging
import sys
import os
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from shared.protocol import LoRaPacket
from node.lora_driver import LoRaDriver
from node import config as node_config

logger = logging.getLogger(__name__)

TX_NODE_ID = "TEST_NODE"


async def run_tx(lora: LoRaDriver, count: int, interval: float) -> None:
    logger.info("Modo TX: enviando %d paquetes con intervalo %.1fs", count, interval)
    for seq in range(1, count + 1):
        pkt = LoRaPacket.create(
            node_id=TX_NODE_ID, temp=25.0, hum=60.0, seq=seq
        )
        payload = pkt.to_bytes()
        t_start = time.monotonic()
        ok = await lora.send(payload)
        latency = (time.monotonic() - t_start) * 1000
        status = "OK" if ok else "FAIL"
        logger.info("SEQ=%d  %s  latencia=%.1f ms", seq, status, latency)
        if seq < count:
            await asyncio.sleep(interval)
    logger.info("TX completado.")


async def run_rx(
    lora: LoRaDriver, expected_count: int, output_path: str, timeout_s: float = 30.0
) -> None:
    logger.info("Modo RX: esperando %d paquetes (timeout %.0fs)", expected_count, timeout_s)
    results: list[dict] = []
    received = 0
    deadline = asyncio.get_event_loop().time() + timeout_s

    while received < expected_count and asyncio.get_event_loop().time() < deadline:
        remaining_ms = int((deadline - asyncio.get_event_loop().time()) * 1000)
        payload = await lora.receive(timeout_ms=remaining_ms)
        if payload is None:
            break

        rssi = lora.get_last_rssi()
        snr  = lora.get_last_snr()

        if not LoRaPacket.validate_bytes(payload):
            logger.warning("Paquete inválido descartado len=%d", len(payload))
            continue

        try:
            pkt = LoRaPacket.from_bytes(payload)
        except ValueError as exc:
            logger.warning("Error parseando paquete: %s", exc)
            continue

        results.append({
            "seq":   pkt.seq,
            "rssi":  rssi,
            "snr":   snr,
            "len":   len(payload),
            "ts":    pkt.ts,
        })
        received += 1
        logger.info("SEQ=%d  RSSI=%d dBm  SNR=%.1f dB  len=%d", pkt.seq, rssi, snr, len(payload))

    pdr = received / expected_count * 100 if expected_count > 0 else 0
    logger.info(
        "RX completado: %d/%d paquetes recibidos  PDR=%.0f%%", received, expected_count, pdr
    )

    _write_csv(results, output_path, expected_count, pdr)


def _write_csv(
    results: list[dict], path: str, expected: int, pdr: float
) -> None:
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["seq", "rssi", "snr", "len", "ts"])
        writer.writeheader()
        writer.writerows(results)
        f.write(f"\n# Paquetes recibidos: {len(results)}/{expected}  PDR: {pdr:.1f}%\n")
    logger.info("Resultados guardados en %s", path)


async def main_async(args: argparse.Namespace) -> None:
    lora = LoRaDriver(
        spi_bus=node_config.SPI_BUS,
        spi_device=node_config.SPI_DEVICE,
        pin_nss=node_config.LORA_PIN_NSS,
        pin_reset=node_config.LORA_PIN_RESET,
        pin_dio0=node_config.LORA_PIN_DIO0,
        frequency=node_config.LORA_FREQUENCY,
        sf=node_config.LORA_SF,
        bw=node_config.LORA_BW,
        cr=node_config.LORA_CR,
        tx_power=node_config.LORA_TX_POWER,
        preamble=node_config.LORA_PREAMBLE,
    )
    await lora.initialize()

    try:
        if args.mode == "tx":
            await run_tx(lora, args.count, args.interval)
        else:
            await run_rx(lora, args.count, args.output, args.rx_timeout)
    finally:
        lora.close()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    parser = argparse.ArgumentParser(description="Prueba de enlace RF LoRaWAN")
    parser.add_argument("--mode",       required=True, choices=["tx", "rx"])
    parser.add_argument("--count",      type=int,   default=5,               help="Número de paquetes")
    parser.add_argument("--interval",   type=float, default=2.0,             help="Intervalo TX entre paquetes (s)")
    parser.add_argument("--output",     default="resultados.csv",            help="Archivo de salida CSV (modo rx)")
    parser.add_argument("--rx-timeout", type=float, default=60.0,            help="Timeout total RX (s)")
    args = parser.parse_args()

    asyncio.run(main_async(args))


if __name__ == "__main__":
    main()
