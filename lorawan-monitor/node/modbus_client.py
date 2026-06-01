"""
Modbus RTU maestro usando pymodbus 3.x.
Módulo TTL495-V2.0 (MAX485) con control DE/RE automático en /dev/serial0.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Dict, Any, Optional, List

logger = logging.getLogger(__name__)


class ModbusRTUClient:
    def __init__(
        self,
        port: str,
        baudrate: int = 9600,
        timeout: float = 1.0,
    ) -> None:
        self._port = port
        self._baudrate = baudrate
        self._timeout = timeout
        self._client = None

    async def connect(self) -> None:
        try:
            from pymodbus.client import AsyncModbusSerialClient

            self._client = AsyncModbusSerialClient(
                port=self._port,
                baudrate=self._baudrate,
                timeout=self._timeout,
                bytesize=8,
                parity="N",
                stopbits=1,
            )
            await self._client.connect()
            logger.info("Modbus RTU conectado en %s @ %d bps", self._port, self._baudrate)
        except ImportError as exc:
            raise RuntimeError("pymodbus no instalado") from exc

    async def read_holding_registers(
        self,
        slave_id: int,
        address: int,
        count: int,
    ) -> Optional[List[int]]:
        """Lee registros holding. Retorna lista de valores o None si falla."""
        if self._client is None:
            logger.error("Cliente Modbus no inicializado")
            return None
        try:
            result = await self._client.read_holding_registers(
                address=address, count=count, slave=slave_id
            )
            if result.isError():
                logger.warning(
                    "Error Modbus leyendo slave=%d addr=%d: %s", slave_id, address, result
                )
                return None
            return list(result.registers)
        except Exception as exc:
            logger.error("Excepción Modbus: %s", exc)
            return None

    async def poll_device(
        self,
        slave_id: int,
        registers: Dict[str, tuple],
    ) -> Optional[Dict[str, Any]]:
        """
        Polls múltiples registros. registers = {nombre: (address, count, scale)}.
        Retorna dict con valores escalados o None si falla.
        """
        result: Dict[str, Any] = {}
        for name, (address, count, scale) in registers.items():
            values = await self.read_holding_registers(slave_id, address, count)
            if values is None:
                return None
            result[name] = values[0] * scale if count == 1 else [v * scale for v in values]
        return result

    async def disconnect(self) -> None:
        if self._client:
            await self._client.close()
            self._client = None
