# Sistema de Monitoreo Industrial LoRaWAN – FIME UANL 2026

**Autor:** Cristian Alejandro Luna Pineda  
**Asesor:** M.C. Catarino Alor Aguilar  
**Institución:** Facultad de Ingeniería Mecánica y Eléctrica, UANL

Sistema de monitoreo industrial inalámbrico de bajo costo para PyMEs manufactureras.
Utiliza LoRaWAN a 433 MHz (SF7, BW125kHz) para transmitir datos de temperatura/humedad
desde un nodo sensor (Raspberry Pi Zero 2 W) hacia un gateway concentrador (Raspberry Pi 4)
con interfaz web en tiempo real.

**Costo total del prototipo:** ~$4,500 MXN vs >$200,000 MXN de un SCADA comercial equivalente.

---

## Estructura del proyecto

```
lorawan-monitor/
├── node/           Firmware del nodo sensor (RPi Zero 2 W)
├── gateway/        Software del gateway (RPi 4) + API Flask + web
├── shared/         Protocolo de paquetes (compartido)
├── tools/          Utilidades de desarrollo y pruebas de campo
└── tests/          Tests unitarios (pytest)
```

## Hardware requerido

### Nodo sensor (Raspberry Pi Zero 2 W)
- Módulo LoRa Ra-02 (SX1278, 433 MHz) — SPI CE0
- Sensor DHT22 — GPIO4 (pull-up 10kΩ a 3.3V **solo si es sensor bare**; los módulos en breakout PCB ya lo traen integrado)
- Módulo RS-485 **TTL495-V2.0** (MAX485) — UART0 (GPIO14/15) — control DE/RE automático; un MAX485 genérico requiere pin GPIO adicional para DE/RE
- **Capacitor 100µF en línea VCC del Ra-02** (crítico para picos de corriente en TX)

#### Pines SPI del Ra-02 (BCM numbering)

| Señal Ra-02 | GPIO RPi |
|---|---|
| MOSI | GPIO10 |
| MISO | GPIO9 |
| SCK | GPIO11 |
| NSS (CS) | GPIO8 (CE0) |
| RESET | GPIO25 |
| DIO0 | GPIO24 |

### Gateway concentrador (Raspberry Pi 4, 2GB RAM)
- Módulo LoRa Ra-02 (SX1278, 433 MHz) — SPI CE0 (mismos pines que nodo)

## Instalación

### 1. Configuración del SO (ambas RPi)

```bash
# Habilitar SPI
sudo raspi-config  # Interface Options → SPI → Enable
# O directamente:
echo "dtparam=spi=on" | sudo tee -a /boot/config.txt

# Configurar UART: deshabilitar consola serial, habilitar hardware UART
sudo raspi-config  # Interface Options → Serial Port
                   # "Login shell over serial?" → NO
                   # "Serial port hardware enabled?" → YES

# Liberar PL011 a GPIO14/15 (estabilidad Modbus RTU)
# Sin este paso, ttyS0 (mini-UART) puede fallar en baudrate con Modbus RTU
echo "dtoverlay=pi3-miniuart-bt" | sudo tee -a /boot/config.txt

# Instalar dependencias del sistema
sudo apt update && sudo apt install -y python3-pip python3-dev libgpiod2 pigpio
sudo systemctl enable pigpiod && sudo systemctl start pigpiod
sudo reboot

# Verificar: /dev/serial0 debe apuntar a ttyAMA0 (no a ttyS0)
ls -la /dev/serial0
```

### 2. Nodo sensor

```bash
cd lorawan-monitor/node/
pip3 install -r requirements.txt
python3 main.py
```

### 3. Gateway

```bash
cd lorawan-monitor/gateway/
pip3 install -r requirements.txt
sudo mkdir -p /var/lib/lorawan
python3 main.py
```

Web UI disponible en: `http://<ip-gateway>:5000`

### 4. Instalar como servicio systemd (gateway)

```bash
sudo cp lorawan-monitor/gateway/lorawan-gateway.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable lorawan-gateway
sudo systemctl start lorawan-gateway
```

## Desarrollo sin hardware

```bash
# Generar datos simulados cada 5 segundos durante 5 minutos
python lorawan-monitor/tools/simulate_node.py --node-id NODE_SIM --interval 5 --duration 300 \
    --gateway-db /var/lib/lorawan/gateway.db

# Inspeccionar la base de datos por consola
python lorawan-monitor/tools/db_viewer.py --db /var/lib/lorawan/gateway.db
```

## Tests

```bash
pip install -r lorawan-monitor/requirements-dev.txt
pytest lorawan-monitor/tests/ -v
```

## Pruebas de campo (Tabla 5.1 del artículo)

```bash
# En el nodo (TX):
python lorawan-monitor/tools/test_link.py --mode tx --count 5

# En el gateway (RX), guardar resultados:
python lorawan-monitor/tools/test_link.py --mode rx --count 5 --output resultados_100m.csv
```

Puntos de medición: 100 m, 300 m, 500 m, 750 m, 1000 m.

**Métricas objetivo:**
- PDR ≥ 100% hasta 500 m
- Latencia < 210 ms en todo el rango
- PDR ≥ 80% hasta 750 m

## Variables de entorno

| Variable | Default | Descripción |
|---|---|---|
| `NODE_ID` | `NODE_01` | Identificador del nodo |
| `SAMPLE_INTERVAL` | `30` | Intervalo de muestreo DHT22 (s) |
| `MODBUS_POLL_INTERVAL` | `60` | Intervalo de polling Modbus RTU (s) |
| `DB_PATH` | `/var/lib/lorawan/gateway.db` | Ruta a la base de datos |
| `FLASK_PORT` | `5000` | Puerto del servidor web |
| `LOG_LEVEL` | `INFO` | Nivel de logging |

## Notas técnicas críticas

1. **Capacitor 100µF en Ra-02**: Sin él, el módulo presenta reinicios esporádicos durante TX.
2. **SQLite WAL Mode**: Obligatorio para escrituras concurrentes bajo asyncio.
3. **`/dev/serial0`**: Usar alias genérico, no `ttyS0`. Requiere `dtoverlay=pi3-miniuart-bt`.
4. **Validación de paquetes**: Se descartan paquetes < 20 bytes o > 200 bytes antes de parsear JSON.

## Licencia

MIT License — Copyright (c) 2026 Cristian Alejandro Luna Pineda.  
Ver [LICENSE](LICENSE) para el texto completo.
