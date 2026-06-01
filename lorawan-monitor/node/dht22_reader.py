"""Lectura del sensor DHT22 (AM2302) vía adafruit-circuitpython-dht."""
from __future__ import annotations

import asyncio
import logging
from typing import Tuple, Optional

logger = logging.getLogger(__name__)


class DHT22Reader:
    def __init__(self, gpio_pin: int) -> None:
        self._pin = gpio_pin
        self._sensor = None

    def _init_sensor(self) -> None:
        """Importación lazy para no romper en entornos sin hardware."""
        if self._sensor is not None:
            return
        try:
            import board
            import adafruit_dht
            pin = getattr(board, f"D{self._pin}")
            self._sensor = adafruit_dht.DHT22(pin, use_pulseio=False)
        except (ImportError, AttributeError) as exc:
            raise RuntimeError(f"No se pudo inicializar DHT22 en pin {self._pin}: {exc}") from exc

    async def read(self) -> Tuple[float, float]:
        """Retorna (temperatura_C, humedad_%) o lanza excepción."""
        self._init_sensor()
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._blocking_read)

    def _blocking_read(self) -> Tuple[float, float]:
        try:
            temp = self._sensor.temperature
            hum = self._sensor.humidity
            if temp is None or hum is None:
                raise ValueError("DHT22 devolvió None")
            return float(temp), float(hum)
        except Exception as exc:
            raise RuntimeError(f"Error leyendo DHT22: {exc}") from exc

    def close(self) -> None:
        if self._sensor:
            try:
                self._sensor.exit()
            except Exception:
                pass
            self._sensor = None
