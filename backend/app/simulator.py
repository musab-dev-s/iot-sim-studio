import asyncio
import json
import math
import random
import threading
import time
from datetime import datetime, timezone
from typing import Callable

import paho.mqtt.client as mqtt


class DeviceWorker:
    def __init__(self, config: dict, emit_fn: Callable[[dict], None]):
        self.config = config
        self.device_id = config["id"]
        self.emit_fn = emit_fn
        self.stop_event = threading.Event()
        self.abrupt_stop = False
        self.thread: threading.Thread | None = None
        self.client: mqtt.Client | None = None
        self.topic_telemetry = f"sim/{self.device_id}/telemetry"
        self.topic_status = f"sim/{self.device_id}/status"
        self.topic_cmd = f"sim/{self.device_id}/cmd"

    def _generate_payload(self, step: int) -> dict:
        pattern = self.config["pattern"]
        base_t = self.config["base_temp"]
        base_h = self.config["base_humidity"]

        if pattern == "static":
            temp, hum = base_t, base_h
        elif pattern == "random":
            temp = base_t + random.uniform(-3.0, 3.0)
            hum = base_h + random.uniform(-5.0, 5.0)
        elif pattern == "spike":
            spike = 12.0 if random.random() < 0.15 else 0.0
            temp = base_t + spike + random.uniform(-0.5, 0.5)
            hum = base_h + random.uniform(-2.0, 2.0)
        else:
            temp = base_t + 3.0 * math.sin(step / 5.0) + random.uniform(-0.3, 0.3)
            hum = base_h + 2.0 * math.cos(step / 7.0) + random.uniform(-0.5, 0.5)

        return {
            "device_id": self.device_id,
            "ts": datetime.now(timezone.utc).isoformat(),
            "temperature": round(temp, 2),
            "humidity": round(hum, 2),
            "rssi": random.randint(-75, -45),
        }

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code == 0:
            client.publish(self.topic_status, json.dumps({"state": "online"}), qos=1, retain=True)
            client.subscribe(self.topic_cmd, qos=1)
            self.emit_fn({"type": "status", "device_id": self.device_id, "topic": self.topic_status, "payload": {"state": "online"}})

    def _on_message(self, client, userdata, msg):
        raw = msg.payload.decode("utf-8", errors="replace")
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = raw
        self.emit_fn({"type": "cmd", "device_id": self.device_id, "topic": msg.topic, "payload": payload})

    def _run(self):
        self.client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id=self.device_id,
        )
        self.client.will_set(
            self.topic_status,
            payload=json.dumps({"state": "offline", "reason": "unexpected_disconnect"}),
            qos=1,
            retain=True,
        )
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message
        self.client.reconnect_delay_set(min_delay=1, max_delay=30)

        try:
            self.client.connect(self.config["broker_host"], self.config["broker_port"], keepalive=15)
            self.client.loop_start()
            step = 0
            while not self.stop_event.is_set():
                payload = self._generate_payload(step)
                self.client.publish(self.topic_telemetry, json.dumps(payload), qos=0)
                self.emit_fn({"type": "telemetry", "device_id": self.device_id, "topic": self.topic_telemetry, "payload": payload})
                step += 1
                self.stop_event.wait(self.config["interval_sec"])
        finally:
            if self.client:
                if self.abrupt_stop:
                    # Force-close raw socket without MQTT DISCONNECT so Broker triggers LWT
                    self.client.loop_stop()
                    try:
                        sock = self.client.socket()
                        if sock:
                            sock.close()
                    except Exception:
                        pass
                else:
                    self.client.publish(self.topic_status, json.dumps({"state": "offline", "reason": "graceful"}), qos=1, retain=True)
                    time.sleep(0.2)
                    self.client.loop_stop()
                    self.client.disconnect()

    def start(self):
        self.abrupt_stop = False
        self.stop_event.clear()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def stop(self):
        self.abrupt_stop = False
        self.stop_event.set()
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=3)

    def crash(self):
        self.abrupt_stop = True
        self.stop_event.set()
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=3)
        self.emit_fn({
            "type": "fault",
            "device_id": self.device_id,
            "topic": self.topic_status,
            "payload": {"fault": "abrupt_disconnect", "note": "Broker will emit LWT after keepalive (~15-22s)"},
        })

    def send_bad_json(self):
        bad_payload = '{"device_id":"' + self.device_id + '","temperature":99.9, BROKEN'
        if self.client and self.is_running:
            self.client.publish(self.topic_telemetry, bad_payload, qos=0)
        self.emit_fn({
            "type": "fault",
            "device_id": self.device_id,
            "topic": self.topic_telemetry,
            "payload": bad_payload,
        })

    def send_cmd(self, raw_payload: str):
        if self.client and self.is_running:
            self.client.publish(self.topic_cmd, raw_payload, qos=1)
        else:
            temp = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2)
            temp.connect(self.config["broker_host"], self.config["broker_port"], keepalive=15)
            temp.publish(self.topic_cmd, raw_payload, qos=1)
            temp.disconnect()

    @property
    def is_running(self) -> bool:
        return self.thread is not None and self.thread.is_alive()


class SimulatorManager:
    def __init__(self):
        self.workers: dict[str, DeviceWorker] = {}
        self.ws_clients: set = set()
        self.loop: asyncio.AbstractEventLoop | None = None

    def set_loop(self, loop: asyncio.AbstractEventLoop):
        self.loop = loop

    def emit(self, event: dict):
        if not self.loop or not self.ws_clients:
            return
        asyncio.run_coroutine_threadsafe(self._broadcast(event), self.loop)

    async def _broadcast(self, event: dict):
        dead = []
        for ws in list(self.ws_clients):
            try:
                await ws.send_json(event)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.ws_clients.discard(ws)

    def start_device(self, config: dict):
        did = config["id"]
        if did in self.workers and self.workers[did].is_running:
            return
        worker = DeviceWorker(config, self.emit)
        self.workers[did] = worker
        worker.start()

    def stop_device(self, device_id: str):
        worker = self.workers.pop(device_id, None)
        if worker:
            worker.stop()

    def crash_device(self, device_id: str) -> bool:
        worker = self.workers.pop(device_id, None)
        if not worker:
            return False
        worker.crash()
        return True

    def send_bad_json(self, config: dict) -> bool:
        did = config["id"]
        worker = self.workers.get(did)
        if not worker or not worker.is_running:
            return False
        worker.send_bad_json()
        return True

    def send_cmd(self, config: dict, payload: str):
        did = config["id"]
        worker = self.workers.get(did)
        if worker and worker.is_running:
            worker.send_cmd(payload)
        else:
            temp = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2)
            temp.connect(config["broker_host"], config["broker_port"], keepalive=15)
            temp.publish(f"sim/{did}/cmd", payload, qos=1)
            temp.disconnect()

    def is_running(self, device_id: str) -> bool:
        worker = self.workers.get(device_id)
        return bool(worker and worker.is_running)

    def stop_all(self):
        for did in list(self.workers.keys()):
            self.stop_device(did)
