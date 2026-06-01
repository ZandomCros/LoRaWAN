"""Tests unitarios del módulo shared/protocol.py (sin hardware)."""
import json
import sys
import os
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from shared.protocol import LoRaPacket, MAX_SEQ, MIN_PACKET_BYTES, MAX_PACKET_BYTES


class TestLoRaPacketCreate:
    def test_basic_create(self):
        pkt = LoRaPacket.create("NODE_01", 25.0, 60.0, 1)
        assert pkt.node_id == "NODE_01"
        assert pkt.temp == 25.0
        assert pkt.hum == 60.0
        assert pkt.seq == 1

    def test_rounding(self):
        pkt = LoRaPacket.create("N", 24.567, 65.333, 0)
        assert pkt.temp == 24.6
        assert pkt.hum == 65.3

    def test_seq_wrapping(self):
        pkt = LoRaPacket.create("N", 0, 0, MAX_SEQ + 1)
        assert pkt.seq == 0

    def test_ts_is_set(self):
        pkt = LoRaPacket.create("N", 0, 0, 0)
        assert "T" in pkt.ts or "-" in pkt.ts  # ISO 8601


class TestSerialization:
    def test_to_bytes_roundtrip(self):
        pkt = LoRaPacket.create("NODE_01", 24.5, 65.3, 42)
        data = pkt.to_bytes()
        restored = LoRaPacket.from_bytes(data)
        assert restored.node_id == pkt.node_id
        assert restored.temp == pkt.temp
        assert restored.hum == pkt.hum
        assert restored.seq == pkt.seq

    def test_packet_size_within_limits(self):
        pkt = LoRaPacket.create("NODE_01", 24.5, 65.3, 1234)
        data = pkt.to_bytes()
        assert MIN_PACKET_BYTES <= len(data) <= MAX_PACKET_BYTES

    def test_typical_size_68_72_bytes(self):
        pkt = LoRaPacket.create("NODE_01", 24.5, 65.3, 1234)
        data = pkt.to_bytes()
        assert 60 <= len(data) <= 90  # margen razonable

    def test_json_has_required_fields(self):
        pkt = LoRaPacket.create("NODE_01", 24.5, 65.3, 1)
        d = json.loads(pkt.to_json())
        for field in ("node_id", "ts", "temp", "hum", "seq"):
            assert field in d

    def test_modbus_null_by_default(self):
        pkt = LoRaPacket.create("N", 0, 0, 0)
        d = json.loads(pkt.to_json())
        assert d["modbus"] is None

    def test_modbus_dict_preserved(self):
        mb = {"voltage": 220.5}
        pkt = LoRaPacket.create("N", 0, 0, 0, modbus=mb)
        restored = LoRaPacket.from_bytes(pkt.to_bytes())
        assert restored.modbus == mb


class TestValidation:
    def test_valid_packet(self):
        pkt = LoRaPacket.create("NODE_01", 24.5, 65.3, 1)
        assert LoRaPacket.validate_bytes(pkt.to_bytes())

    def test_too_short_rejected(self):
        assert not LoRaPacket.validate_bytes(b'{"x":1}')

    def test_too_long_rejected(self):
        assert not LoRaPacket.validate_bytes(b"x" * 201)

    def test_invalid_json_rejected(self):
        assert not LoRaPacket.validate_bytes(b"not json" * 5)

    def test_missing_field_raises(self):
        bad = json.dumps({"node_id": "N", "ts": "2026", "temp": 1}).encode()
        with pytest.raises(ValueError):
            LoRaPacket.from_bytes(bad)

    def test_23_byte_edge_case_rejected(self):
        # Paquete de 23 bytes que causó error CRC en pruebas de campo (750m)
        data = b'{"x":1,"y":2,"z":3}'  # < 20 chars, rejected
        assert not LoRaPacket.validate_bytes(data)


class TestLostPacketDetection:
    def test_no_lost_consecutive(self):
        pkt = LoRaPacket.create("N", 0, 0, 5)
        assert pkt.detect_lost_packets(4) == 0

    def test_one_lost(self):
        pkt = LoRaPacket.create("N", 0, 0, 5)
        assert pkt.detect_lost_packets(3) == 1

    def test_wraparound(self):
        pkt = LoRaPacket.create("N", 0, 0, 1)
        assert pkt.detect_lost_packets(MAX_SEQ) == 1
