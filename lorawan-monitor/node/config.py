"""Parámetros configurables del nodo sensor."""
import os

# ── LoRa ────────────────────────────────────────────────────────────────────
LORA_FREQUENCY = 433_000_000   # 433 MHz
LORA_SF = 7                    # Spreading Factor 7
LORA_BW = 125_000              # Bandwidth 125 kHz
LORA_CR = 5                    # Coding Rate 4/5
LORA_TX_POWER = 17             # dBm (máximo Ra-02)
LORA_PREAMBLE = 8

# ── Pines GPIO (BCM numbering) ───────────────────────────────────────────────
LORA_PIN_NSS = 8
LORA_PIN_RESET = 25
LORA_PIN_DIO0 = 24

# SPI
SPI_BUS = 0
SPI_DEVICE = 0

# ── Sensor DHT22 ─────────────────────────────────────────────────────────────
DHT22_PIN = 4

# ── RS-485 / Modbus ──────────────────────────────────────────────────────────
# Usar /dev/serial0 (alias genérico). En RPi Zero 2W, agregar en /boot/config.txt:
#   dtoverlay=pi3-miniuart-bt
# para liberar el PL011 (UART completo) a GPIO14/15 y evitar baudrate inestable.
MODBUS_PORT = "/dev/serial0"
MODBUS_BAUDRATE = 9600
MODBUS_TIMEOUT = 1.0

# ── Aplicación ───────────────────────────────────────────────────────────────
NODE_ID: str = os.environ.get("NODE_ID", "NODE_01")
SAMPLE_INTERVAL: int = int(os.environ.get("SAMPLE_INTERVAL", "30"))
MODBUS_POLL_INTERVAL: int = int(os.environ.get("MODBUS_POLL_INTERVAL", "60"))
MAX_TX_RETRIES: int = 3
RETRY_BACKOFF_BASE: float = 2.0

# ── Logging ──────────────────────────────────────────────────────────────────
LOG_LEVEL: str = os.environ.get("LOG_LEVEL", "INFO")
LOG_FILE: str = "/var/log/lorawan-node.log"
LOG_MAX_BYTES: int = 1_048_576   # 1 MB
LOG_BACKUP_COUNT: int = 3
