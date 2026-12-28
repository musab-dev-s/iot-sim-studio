import json
import math
import random
import time
from datetime import datetime, timezone
import paho.mqtt.client as mqtt

BROKER_HOST = "localhost"
BROKER_PORT = 1883
DEVICE_ID = "esp32-sim-01"

TOPIC_TELEMETRY = f"sim/{DEVICE_ID}/telemetry"
TOPIC_STATUS = f"sim/{DEVICE_ID}/status"
TOPIC_CMD = f"sim/{DEVICE_ID}/cmd"

def make_telemetry(step: int) -> dict:
    temp = round(24.0 + 3.0 * math.sin(step / 5.0) + random.uniform(-0.3, 0.3), 2)
    humidity = round(50.0 + random.uniform(-2.0, 2.0), 2)
    return {
        "device_id": DEVICE_ID,
        "ts": datetime.now(timezone.utc).isoformat(),
        "temperature": temp,
        "humidity": humidity,
        "rssi": random.randint(-75, -45),
    }

def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code == 0:
        print(f"[CONNECTED] {DEVICE_ID}")
        client.publish(TOPIC_STATUS, json.dumps({"state": "online"}), qos=1, retain=True)
        client.subscribe(TOPIC_CMD, qos=1)
    else:
        print(f"[ERROR] code={reason_code}")

def on_message(client, userdata, msg):
    print(f"[CMD RECEIVED] {msg.topic} -> {msg.payload.decode('utf-8', errors='replace')}")

client = mqtt.Client(
    callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
    client_id=DEVICE_ID,
)
client.will_set(
    TOPIC_STATUS,
    payload=json.dumps({"state": "offline", "reason": "unexpected_disconnect"}),
    qos=1,
    retain=True,
)
client.on_connect = on_connect
client.on_message = on_message
client.connect(BROKER_HOST, BROKER_PORT, keepalive=15)
client.loop_start()

step = 0
try:
    while True:
        data = make_telemetry(step)
        client.publish(TOPIC_TELEMETRY, json.dumps(data), qos=0)
        print(f"[TX] {data}")
        step += 1
        time.sleep(2)
except KeyboardInterrupt:
    client.publish(TOPIC_STATUS, json.dumps({"state": "offline", "reason": "graceful"}), qos=1, retain=True)
    time.sleep(0.3)
finally:
    client.loop_stop()
    client.disconnect()
