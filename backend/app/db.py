import os
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "sim_studio.db"
DEFAULT_BROKER_HOST = os.getenv("DEFAULT_BROKER_HOST", "localhost")
DEFAULT_BROKER_PORT = int(os.getenv("DEFAULT_BROKER_PORT", "1883"))


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS devices (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                broker_host TEXT NOT NULL DEFAULT 'localhost',
                broker_port INTEGER NOT NULL DEFAULT 1883,
                interval_sec REAL NOT NULL DEFAULT 2.0,
                pattern TEXT NOT NULL DEFAULT 'sine',
                base_temp REAL NOT NULL DEFAULT 24.0,
                base_humidity REAL NOT NULL DEFAULT 50.0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        # Seed one demo device when the database is empty (useful on cloud demo)
        count = conn.execute("SELECT COUNT(*) FROM devices").fetchone()[0]
        if count == 0:
            conn.execute(
                """
                INSERT INTO devices (id, name, broker_host, broker_port, interval_sec, pattern, base_temp, base_humidity)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                ("demo-sensor-01", "Demo Temp Sensor", DEFAULT_BROKER_HOST, DEFAULT_BROKER_PORT, 2.0, "sine", 24.0, 50.0),
            )
        conn.commit()


def list_devices() -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM devices ORDER BY created_at DESC").fetchall()
        return [dict(r) for r in rows]


def get_device(device_id: str) -> dict | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM devices WHERE id = ?", (device_id,)).fetchone()
        return dict(row) if row else None


def create_device(data: dict) -> dict:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO devices (id, name, broker_host, broker_port, interval_sec, pattern, base_temp, base_humidity)
            VALUES (:id, :name, :broker_host, :broker_port, :interval_sec, :pattern, :base_temp, :base_humidity)
            """,
            data,
        )
        conn.commit()
    return get_device(data["id"])


def delete_device(device_id: str) -> bool:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM devices WHERE id = ?", (device_id,))
        conn.commit()
        return cur.rowcount > 0
