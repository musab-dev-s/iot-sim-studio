# IoT Sim Studio
**Live Demo:** https://iot-sim-studio.onrender.com

A lightweight, local-first **MQTT & IoT device simulator and testing studio** built with FastAPI, SQLite, WebSockets, and Chart.js.

Simulate multiple virtual sensors on your laptop without buying hardware, inspect live MQTT messages, inject real faults (abrupt LWT disconnects and malformed JSON), export telemetry to CSV, and save/import device scenarios as JSON.

## Features

- **Multi-device MQTT simulator** supporting `sine`, `random`, `spike`, and `static` telemetry patterns.
- **Standard MQTT topic hierarchy** with QoS, retained status messages, and **Last Will and Testament (LWT)**.
- **Fault injection tools**:
  - **Crash (LWT):** abruptly closes the raw TCP socket without sending `MQTT DISCONNECT` so the broker emits the configured LWT payload.
  - **Bad JSON:** publishes malformed JSON payloads to `telemetry` to test backend parser resilience.
- **Live Command Tester:** publish `/cmd` payloads directly from the browser UI.
- **Real-time Dashboard:** Dark-mode web UI with live WebSocket stream, Chart.js temperature chart, and color-coded MQTT Inspector.
- **Portable Scenarios & Logs:** Export/Import device lists as JSON and export captured telemetry to CSV.

## MQTT Topic Hierarchy

| Topic | Direction | QoS | Retained | Purpose |
| :--- | :--- | :---: | :---: | :--- |
| `sim/{device_id}/telemetry` | Device -> Broker | 0 | No | Periodic JSON sensor readings |
| `sim/{device_id}/status` | Device -> Broker | 1 | Yes | `online` / `offline` status + LWT |
| `sim/{device_id}/cmd` | Broker -> Device | 1 | No | Incoming command payloads |

## Tech Stack

- **Broker:** Eclipse Mosquitto (local TCP `1883`)
- **Backend:** Python, FastAPI, `paho-mqtt`, WebSockets, SQLite
- **Frontend:** HTML, Tailwind CSS (CDN), Chart.js (CDN)

## Quick Start (Windows PowerShell)

1. Install **Python 3.10+** and **Eclipse Mosquitto** (`https://mosquitto.org/download/`).
2. Clone the repository and set up a virtual environment:

```powershell
git clone [https://github.com/YOUR_USERNAME/iot-sim-studio.git](https://github.com/YOUR_USERNAME/iot-sim-studio.git)
cd iot-sim-studio
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r .\backend\requirements.txt
