import os
from typing import Literal
from pydantic import BaseModel, Field

DEFAULT_BROKER_HOST = os.getenv("DEFAULT_BROKER_HOST", "localhost")
DEFAULT_BROKER_PORT = int(os.getenv("DEFAULT_BROKER_PORT", "1883"))


class DeviceCreate(BaseModel):
    id: str = Field(..., pattern=r"^[a-zA-Z0-9_-]+$", examples=["esp32-lab-01"])
    name: str = Field(..., min_length=1, examples=["Lab Temperature Sensor"])
    broker_host: str = Field(default_factory=lambda: DEFAULT_BROKER_HOST)
    broker_port: int = Field(default_factory=lambda: DEFAULT_BROKER_PORT, ge=1, le=65535)
    interval_sec: float = Field(2.0, ge=0.2, le=3600)
    pattern: Literal["static", "random", "sine", "spike"] = "sine"
    base_temp: float = 24.0
    base_humidity: float = 50.0


class DeviceOut(DeviceCreate):
    running: bool = False
