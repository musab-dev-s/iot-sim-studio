import asyncio
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

from . import db
from .schemas import DeviceCreate, DeviceOut
from .simulator import SimulatorManager

manager = SimulatorManager()
DASHBOARD_FILE = Path(__file__).resolve().parent / "dashboard.html"


class CmdPayload(BaseModel):
    payload: str = '{"action":"reboot"}'


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    manager.set_loop(asyncio.get_running_loop())
    yield
    manager.stop_all()


app = FastAPI(title="IoT Sim Studio API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", include_in_schema=False)
def serve_dashboard():
    return FileResponse(DASHBOARD_FILE)


@app.get("/devices", response_model=list[DeviceOut])
def list_all_devices():
    rows = db.list_devices()
    return [DeviceOut(**row, running=manager.is_running(row["id"])) for row in rows]


@app.post("/devices", response_model=DeviceOut, status_code=201)
def add_device(payload: DeviceCreate):
    try:
        row = db.create_device(payload.model_dump())
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Device ID already exists")
    return DeviceOut(**row, running=False)


@app.get("/scenarios/export")
def export_scenario():
    rows = db.list_devices()
    keys = ["id", "name", "broker_host", "broker_port", "interval_sec", "pattern", "base_temp", "base_humidity"]
    return [{k: row[k] for k in keys} for row in rows]


@app.post("/scenarios/import")
def import_scenario(devices: list[DeviceCreate]):
    imported, skipped = 0, 0
    for dev in devices:
        try:
            db.create_device(dev.model_dump())
            imported += 1
        except sqlite3.IntegrityError:
            skipped += 1
    return {"imported": imported, "skipped": skipped}


@app.post("/devices/{device_id}/start")
def start_device(device_id: str):
    row = db.get_device(device_id)
    if not row:
        raise HTTPException(status_code=404, detail="Device not found")
    manager.start_device(row)
    return {"device_id": device_id, "running": True}


@app.post("/devices/{device_id}/stop")
def stop_device(device_id: str):
    manager.stop_device(device_id)
    return {"device_id": device_id, "running": False}


@app.post("/devices/{device_id}/crash")
def crash_device(device_id: str):
    if not manager.crash_device(device_id):
        raise HTTPException(status_code=400, detail="Device is not running")
    return {"device_id": device_id, "crashed": True}


@app.post("/devices/{device_id}/bad-json")
def bad_json_device(device_id: str):
    row = db.get_device(device_id)
    if not row:
        raise HTTPException(status_code=404, detail="Device not found")
    if not manager.send_bad_json(row):
        raise HTTPException(status_code=400, detail="Device is not running")
    return {"device_id": device_id, "sent": "malformed_json"}


@app.post("/devices/{device_id}/cmd")
def send_cmd(device_id: str, body: CmdPayload):
    row = db.get_device(device_id)
    if not row:
        raise HTTPException(status_code=404, detail="Device not found")
    manager.send_cmd(row, body.payload)
    return {"device_id": device_id, "topic": f"sim/{device_id}/cmd", "sent": body.payload}


@app.delete("/devices/{device_id}")
def remove_device(device_id: str):
    manager.stop_device(device_id)
    if not db.delete_device(device_id):
        raise HTTPException(status_code=404, detail="Device not found")
    return {"deleted": device_id}


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    manager.ws_clients.add(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        manager.ws_clients.discard(ws)
