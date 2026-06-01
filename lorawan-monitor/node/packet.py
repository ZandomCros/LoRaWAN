"""Serialización/deserialización de paquetes JSON para el nodo sensor."""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from shared.protocol import LoRaPacket, MAX_SEQ  # noqa: E402


class PacketBuilder:
    """Construye paquetes con número de secuencia auto-incremental."""

    def __init__(self, node_id: str) -> None:
        self._node_id = node_id
        self._seq: int = 0

    def build(
        self,
        temp: float,
        hum: float,
        rssi_node: int = -999,
        modbus=None,
    ) -> LoRaPacket:
        pkt = LoRaPacket.create(
            node_id=self._node_id,
            temp=temp,
            hum=hum,
            seq=self._seq,
            rssi_node=rssi_node,
            modbus=modbus,
        )
        self._seq = (self._seq + 1) % (MAX_SEQ + 1)
        return pkt
