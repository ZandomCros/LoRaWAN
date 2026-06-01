"""
Driver SX1278 (Ra-02 433 MHz) vía SPI para Raspberry Pi.
Implementación directa sobre spidev + RPi.GPIO sin capas adicionales.
"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Optional

logger = logging.getLogger(__name__)

# ── Registros SX1278 ─────────────────────────────────────────────────────────
REG_FIFO = 0x00
REG_OP_MODE = 0x01
REG_FR_MSB = 0x06
REG_FR_MID = 0x07
REG_FR_LSB = 0x08
REG_PA_CONFIG = 0x09
REG_OCP = 0x0B
REG_LNA = 0x0C
REG_FIFO_ADDR_PTR = 0x0D
REG_FIFO_TX_BASE_ADDR = 0x0E
REG_FIFO_RX_BASE_ADDR = 0x0F
REG_FIFO_RX_CURRENT_ADDR = 0x10
REG_IRQ_FLAGS = 0x12
REG_RX_NB_BYTES = 0x13
REG_PKT_SNR_VALUE = 0x19
REG_PKT_RSSI_VALUE = 0x1A
REG_MODEM_CONFIG1 = 0x1D
REG_MODEM_CONFIG2 = 0x1E
REG_SYMB_TIMEOUT_LSB = 0x1F
REG_PREAMBLE_MSB = 0x20
REG_PREAMBLE_LSB = 0x21
REG_PAYLOAD_LENGTH = 0x22
REG_MODEM_CONFIG3 = 0x26
REG_SYNC_WORD = 0x39
REG_DIO_MAPPING1 = 0x40
REG_VERSION = 0x42
REG_PA_DAC = 0x4D

# Modos de operación
MODE_LONG_RANGE = 0x80
MODE_SLEEP = 0x00
MODE_STDBY = 0x01
MODE_TX = 0x03
MODE_RX_CONTINUOUS = 0x05
MODE_RX_SINGLE = 0x06

# IRQ flags
IRQ_TX_DONE = 0x08
IRQ_PAYLOAD_CRC_ERROR = 0x20
IRQ_RX_DONE = 0x40

FXOSC = 32_000_000  # Frecuencia del oscilador (Hz)
FSTEP = FXOSC / (2**19)

SX1278_VERSION = 0x12


class LoRaDriver:
    """Driver asíncrono para el módulo Ra-02 (SX1278)."""

    def __init__(
        self,
        spi_bus: int,
        spi_device: int,
        pin_nss: int,
        pin_reset: int,
        pin_dio0: int,
        frequency: int = 433_000_000,
        sf: int = 7,
        bw: int = 125_000,
        cr: int = 5,
        tx_power: int = 17,
        preamble: int = 8,
    ) -> None:
        self._spi_bus = spi_bus
        self._spi_device = spi_device
        self._pin_nss = pin_nss
        self._pin_reset = pin_reset
        self._pin_dio0 = pin_dio0
        self._frequency = frequency
        self._sf = sf
        self._bw = bw
        self._cr = cr
        self._tx_power = tx_power
        self._preamble = preamble
        self._last_rssi: int = -999
        self._last_snr: float = 0.0
        self._spi = None
        self._gpio = None

    async def initialize(self) -> None:
        """Configura registros SX1278. Llama una sola vez al arrancar."""
        try:
            import spidev
            import RPi.GPIO as GPIO

            self._gpio = GPIO
            GPIO.setmode(GPIO.BCM)
            GPIO.setwarnings(False)
            GPIO.setup(self._pin_nss, GPIO.OUT, initial=GPIO.HIGH)
            GPIO.setup(self._pin_reset, GPIO.OUT, initial=GPIO.HIGH)
            GPIO.setup(self._pin_dio0, GPIO.IN)

            self._spi = spidev.SpiDev()
            self._spi.open(self._spi_bus, self._spi_device)
            self._spi.max_speed_hz = 5_000_000
            self._spi.mode = 0b00

            await self._reset()

            version = self._read_reg(REG_VERSION)
            if version != SX1278_VERSION:
                raise RuntimeError(
                    f"SX1278 no detectado. REG_VERSION=0x{version:02X} (esperado 0x12)"
                )

            self._write_reg(REG_OP_MODE, MODE_LONG_RANGE | MODE_SLEEP)
            await asyncio.sleep(0.01)

            self._set_frequency(self._frequency)
            self._set_bandwidth(self._bw)
            self._set_coding_rate(self._cr)
            self._set_spreading_factor(self._sf)
            self._set_tx_power(self._tx_power)
            self._write_reg(REG_PREAMBLE_MSB, (self._preamble >> 8) & 0xFF)
            self._write_reg(REG_PREAMBLE_LSB, self._preamble & 0xFF)
            self._write_reg(REG_MODEM_CONFIG3, 0x04)  # LNA auto gain
            self._write_reg(REG_SYNC_WORD, 0x12)       # Sync word privado
            self._write_reg(REG_FIFO_TX_BASE_ADDR, 0x00)
            self._write_reg(REG_FIFO_RX_BASE_ADDR, 0x00)
            self._write_reg(REG_LNA, 0x23)             # LNA gain máximo + boost

            self._write_reg(REG_OP_MODE, MODE_LONG_RANGE | MODE_STDBY)
            logger.info("SX1278 inicializado. Frecuencia=%d Hz, SF=%d", self._frequency, self._sf)
        except ImportError:
            logger.error("spidev o RPi.GPIO no disponibles. ¿Ejecutando fuera de RPi?")
            raise

    async def send(self, payload: bytes) -> bool:
        """Transmite payload y espera TX Done. Retorna True si tuvo éxito."""
        try:
            self._write_reg(REG_OP_MODE, MODE_LONG_RANGE | MODE_STDBY)
            self._write_reg(REG_FIFO_ADDR_PTR, 0x00)
            self._write_reg(REG_PAYLOAD_LENGTH, len(payload))
            for byte in payload:
                self._write_reg(REG_FIFO, byte)

            self._write_reg(REG_DIO_MAPPING1, 0x40)  # DIO0 = TX Done
            self._write_reg(REG_IRQ_FLAGS, 0xFF)      # Limpiar flags
            self._write_reg(REG_OP_MODE, MODE_LONG_RANGE | MODE_TX)

            # Esperar TX Done por DIO0 (timeout ~5s para SF7)
            deadline = asyncio.get_event_loop().time() + 5.0
            while asyncio.get_event_loop().time() < deadline:
                if self._gpio.input(self._pin_dio0):
                    break
                await asyncio.sleep(0.005)
            else:
                logger.warning("TX timeout")
                return False

            irq = self._read_reg(REG_IRQ_FLAGS)
            self._write_reg(REG_IRQ_FLAGS, 0xFF)
            self._write_reg(REG_OP_MODE, MODE_LONG_RANGE | MODE_STDBY)
            return bool(irq & IRQ_TX_DONE)
        except Exception as exc:
            logger.error("Error en TX: %s", exc)
            return False

    async def receive(self, timeout_ms: Optional[int] = None) -> Optional[bytes]:
        """Escucha en modo RX continuo. Retorna payload o None si timeout."""
        try:
            self._write_reg(REG_DIO_MAPPING1, 0x00)  # DIO0 = RX Done
            self._write_reg(REG_FIFO_ADDR_PTR, self._read_reg(REG_FIFO_RX_BASE_ADDR))
            self._write_reg(REG_IRQ_FLAGS, 0xFF)
            self._write_reg(REG_OP_MODE, MODE_LONG_RANGE | MODE_RX_CONTINUOUS)

            timeout_s = timeout_ms / 1000.0 if timeout_ms else None
            deadline = asyncio.get_event_loop().time() + timeout_s if timeout_s else None

            while True:
                if self._gpio.input(self._pin_dio0):
                    break
                if deadline and asyncio.get_event_loop().time() > deadline:
                    return None
                await asyncio.sleep(0.005)

            irq = self._read_reg(REG_IRQ_FLAGS)
            self._write_reg(REG_IRQ_FLAGS, 0xFF)

            if irq & IRQ_PAYLOAD_CRC_ERROR:
                logger.warning("CRC error en paquete recibido")
                return None

            if not (irq & IRQ_RX_DONE):
                return None

            self._last_snr = (self._read_reg(REG_PKT_SNR_VALUE) & 0xFF) / 4.0
            rssi_raw = self._read_reg(REG_PKT_RSSI_VALUE)
            self._last_rssi = -157 + rssi_raw  # Corrección para HF (>525 MHz: -157, LF <525: -164)

            nb = self._read_reg(REG_RX_NB_BYTES)
            self._write_reg(REG_FIFO_ADDR_PTR, self._read_reg(REG_FIFO_RX_CURRENT_ADDR))
            payload = bytes(self._read_reg(REG_FIFO) for _ in range(nb))
            return payload
        except Exception as exc:
            logger.error("Error en RX: %s", exc)
            return None

    def get_last_rssi(self) -> int:
        return self._last_rssi

    def get_last_snr(self) -> float:
        return self._last_snr

    def close(self) -> None:
        if self._spi:
            self._spi.close()
        if self._gpio:
            self._gpio.cleanup()

    # ── Métodos privados ──────────────────────────────────────────────────────

    async def _reset(self) -> None:
        self._gpio.output(self._pin_reset, self._gpio.LOW)
        await asyncio.sleep(0.01)
        self._gpio.output(self._pin_reset, self._gpio.HIGH)
        await asyncio.sleep(0.01)

    def _write_reg(self, reg: int, value: int) -> None:
        self._gpio.output(self._pin_nss, self._gpio.LOW)
        self._spi.xfer2([reg | 0x80, value & 0xFF])
        self._gpio.output(self._pin_nss, self._gpio.HIGH)

    def _read_reg(self, reg: int) -> int:
        self._gpio.output(self._pin_nss, self._gpio.LOW)
        result = self._spi.xfer2([reg & 0x7F, 0x00])
        self._gpio.output(self._pin_nss, self._gpio.HIGH)
        return result[1]

    def _set_frequency(self, freq: int) -> None:
        frf = int(freq / FSTEP)
        self._write_reg(REG_FR_MSB, (frf >> 16) & 0xFF)
        self._write_reg(REG_FR_MID, (frf >> 8) & 0xFF)
        self._write_reg(REG_FR_LSB, frf & 0xFF)

    def _set_bandwidth(self, bw: int) -> None:
        bw_map = {7800: 0, 10400: 1, 15600: 2, 20800: 3, 31250: 4,
                  41700: 5, 62500: 6, 125000: 7, 250000: 8, 500000: 9}
        bw_bits = bw_map.get(bw, 7)
        config1 = self._read_reg(REG_MODEM_CONFIG1)
        self._write_reg(REG_MODEM_CONFIG1, (config1 & 0x0F) | (bw_bits << 4))

    def _set_coding_rate(self, cr: int) -> None:
        cr_bits = (cr - 4) & 0x07  # CR: 5→1, 6→2, 7→3, 8→4
        config1 = self._read_reg(REG_MODEM_CONFIG1)
        self._write_reg(REG_MODEM_CONFIG1, (config1 & 0xF1) | (cr_bits << 1))

    def _set_spreading_factor(self, sf: int) -> None:
        config2 = self._read_reg(REG_MODEM_CONFIG2)
        self._write_reg(REG_MODEM_CONFIG2, (config2 & 0x0F) | (sf << 4))

    def _set_tx_power(self, power: int) -> None:
        if power > 17:
            self._write_reg(REG_PA_DAC, 0x87)
            power = max(5, min(20, power))
        else:
            self._write_reg(REG_PA_DAC, 0x84)
            power = max(2, min(17, power))
        # PA_BOOST pin (bit 7 = 1), MaxPower = 7 (bits 6-4)
        self._write_reg(REG_PA_CONFIG, 0x80 | 0x70 | (power - 2))
