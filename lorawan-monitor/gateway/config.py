"""Parámetros configurables del gateway concentrador."""
import os

# ── LoRa ─────────────────────────────────────────────────────────────────────
LORA_FREQUENCY = 433_000_000
LORA_SF = 7
LORA_BW = 125_000
LORA_CR = 5
LORA_TX_POWER = 17
LORA_PREAMBLE = 8

# ── Pines GPIO (BCM numbering) ────────────────────────────────────────────────
LORA_PIN_NSS = 8
LORA_PIN_RESET = 25
LORA_PIN_DIO0 = 24
SPI_BUS = 0
SPI_DEVICE = 0

# ── Base de datos ─────────────────────────────────────────────────────────────
DB_PATH: str = os.environ.get("DB_PATH", "/var/lib/lorawan/gateway.db")

# ── Flask ─────────────────────────────────────────────────────────────────────
FLASK_HOST: str = os.environ.get("FLASK_HOST", "0.0.0.0")
FLASK_PORT: int = int(os.environ.get("FLASK_PORT", "5000"))
FLASK_DEBUG: bool = os.environ.get("FLASK_DEBUG", "0") == "1"
SECRET_KEY: str = os.environ.get("SECRET_KEY", "lorawan-fime-2026-change-in-prod")

# ── Logging ───────────────────────────────────────────────────────────────────
LOG_LEVEL: str = os.environ.get("LOG_LEVEL", "INFO")
LOG_FILE: str = "/var/log/lorawan-gateway.log"
LOG_MAX_BYTES: int = 5_242_880   # 5 MB
LOG_BACKUP_COUNT: int = 5

# ── Alertas ───────────────────────────────────────────────────────────────────
NODE_OFFLINE_THRESHOLD_MINUTES: int = int(
    os.environ.get("NODE_OFFLINE_THRESHOLD_MINUTES", "5")
)
