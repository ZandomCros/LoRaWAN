"""
Definición del protocolo de paquetes LoRaWAN para el sistema FIME-UANL.
Sin dependencias de hardware — compartido entre nodo y gateway.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, Optional

REQUIRED_FIELDS: frozenset[str] = frozenset({"node_id", "ts", "temp", "hum", "seq"})
MAX_SEQ: int = 65535
MIN_PACKET_BYTES: int = 20
MAX_PACKET_BYTES: int = 200


@dataclass
class LoRaPacket:
    node_id: str
    ts: str
    temp: float
    hum: float
    seq: int
    rssi_node: int = -999
    modbus: Optional[Dict[str, Any]] = None

    @staticmethod
    def create(
        node_id: str,
        temp: float,
        hum: float,
        seq: int,
        rssi_node: int = -999,
        modbus: Optional[Dict[str, Any]] = None,
    ) -> "LoRaPacket":
        ts = datetime.now(timezone.utc).astimezone().isoformat(timespec="microseconds")
        return LoRaPacket(
            node_id=node_id,
            ts=ts,
            temp=round(temp, 1),
            hum=round(hum, 1),
            seq=seq % (MAX_SEQ + 1),
            rssi_node=rssi_node,
            modbus=modbus,
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "node_id": self.node_id,
            "ts": self.ts,
            "temp": round(self.temp, 1),
            "hum": round(self.hum, 1),
            "seq": self.seq,
            "rssi_node": self.rssi_node,
            "modbus": self.modbus,
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), separators=(",", ":"))

    def to_bytes(self) -> bytes:
        return self.to_json().encode("utf-8")

    @staticmethod
    def from_bytes(data: bytes) -> "LoRaPacket":
        if not LoRaPacket.validate_bytes(data):
            raise ValueError(
                f"Paquete inválido: longitud={len(data)}, "
                f"rango=[{MIN_PACKET_BYTES}, {MAX_PACKET_BYTES}]"
            )
        d: Dict[str, Any] = json.loads(data.decode("utf-8"))
        return LoRaPacket.from_dict(d)

    @staticmethod
    def from_dict(d: Dict[str, Any]) -> "LoRaPacket":
        missing = REQUIRED_FIELDS - d.keys()
        if missing:
            raise ValueError(f"Campos requeridos ausentes: {missing}")
        return LoRaPacket(
            node_id=str(d["node_id"]),
            ts=str(d["ts"]),
            temp=float(d["temp"]),
            hum=float(d["hum"]),
            seq=int(d["seq"]),
            rssi_node=int(d.get("rssi_node", -999)),
            modbus=d.get("modbus"),
        )

    @staticmethod
    def validate_bytes(data: bytes) -> bool:
        if not (MIN_PACKET_BYTES <= len(data) <= MAX_PACKET_BYTES):
            return False
        try:
            d = json.loads(data.decode("utf-8"))
            return REQUIRED_FIELDS.issubset(d.keys())
        except (json.JSONDecodeError, UnicodeDecodeError):
            return False

    def detect_lost_packets(self, last_seq: int) -> int:
        """Retorna el número de paquetes perdidos entre last_seq y self.seq."""
        if self.seq > last_seq:
            return self.seq - last_seq - 1
        # wrap-around
        return (MAX_SEQ - last_seq) + self.seq
