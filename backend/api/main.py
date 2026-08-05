"""
FastAPI service: consumes vehicle position events from Kafka, fans them out
over WebSocket to connected map clients.

Scaling story: the Kafka consumer group ("position-consumers") lets you run
many replicas of this service and Kafka will split the topic's partitions
across them automatically. Each replica republishes what it consumes onto a
Redis pub/sub channel, and every replica's WebSocket layer subscribes to that
same channel - so a browser connected to *any* replica sees *all* vehicles,
regardless of which replica's Kafka partitions produced them. That's the
standard pattern for horizontally scaling stateful WebSocket fan-out behind a
load balancer.
"""
from __future__ import annotations

import asyncio
import json
import os
import time
from collections import deque

import redis.asyncio as aioredis
from aiokafka import AIOKafkaConsumer
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

KAFKA_BOOTSTRAP_SERVERS = os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
TOPIC = os.environ.get("VEHICLE_TOPIC", "vehicle-positions")
CONSUMER_GROUP = os.environ.get("CONSUMER_GROUP", "position-consumers")
REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
REDIS_CHANNEL = "positions"
ROUTES_PATH = os.environ.get("ROUTES_PATH", "/app/routes.json")

app = FastAPI(title="Toronto Transit Live Map API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

_websocket_clients: set[WebSocket] = set()
_latest_by_vehicle: dict[str, dict] = {}
_event_timestamps: deque[float] = deque(maxlen=20000)
_routes_cache: list[dict] | None = None


def load_routes() -> list[dict]:
    global _routes_cache
    if _routes_cache is None:
        with open(ROUTES_PATH, "r", encoding="utf-8") as f:
            _routes_cache = json.load(f)
    return _routes_cache


async def kafka_to_redis() -> None:
    """Consumer-group member: Kafka -> Redis pub/sub. Scales horizontally by
    running more replicas of this service under the same CONSUMER_GROUP."""
    redis = aioredis.from_url(REDIS_URL)
    consumer = AIOKafkaConsumer(
        TOPIC,
        bootstrap_servers=KAFKA_BOOTSTRAP_SERVERS,
        group_id=CONSUMER_GROUP,
        value_deserializer=lambda v: json.loads(v.decode("utf-8")),
        auto_offset_reset="latest",
    )

    for attempt in range(30):
        try:
            await consumer.start()
            break
        except Exception as e:
            print(f"Kafka not ready ({e}), retrying ({attempt + 1}/30) ...")
            await asyncio.sleep(2)
    else:
        raise RuntimeError("Could not connect to Kafka")

    print(f"Consuming '{TOPIC}' as group '{CONSUMER_GROUP}' ...")
    try:
        async for msg in consumer:
            event = msg.value
            _latest_by_vehicle[event["vehicle_id"]] = event
            _event_timestamps.append(time.time())
            await redis.publish(REDIS_CHANNEL, json.dumps({"type": "update", "vehicle": event}))
    finally:
        await consumer.stop()
        await redis.close()


async def redis_to_websockets() -> None:
    """Every replica's local fan-out: Redis -> all WebSocket clients attached
    to *this* process."""
    redis = aioredis.from_url(REDIS_URL)
    pubsub = redis.pubsub()
    await pubsub.subscribe(REDIS_CHANNEL)

    async for message in pubsub.listen():
        if message["type"] != "message":
            continue
        data = message["data"]
        dead = []
        for ws in list(_websocket_clients):
            try:
                await ws.send_text(data if isinstance(data, str) else data.decode())
            except Exception:
                dead.append(ws)
        for ws in dead:
            _websocket_clients.discard(ws)


# asyncio.create_task() only holds a *weak* reference to the task - without
# keeping our own strong reference here, the event loop is free to garbage
# collect these mid-execution, silently killing the Kafka consumer.
_background_tasks: set[asyncio.Task] = set()


def _log_if_failed(task: asyncio.Task) -> None:
    if not task.cancelled() and task.exception() is not None:
        import traceback

        traceback.print_exception(task.exception())


@app.on_event("startup")
async def startup() -> None:
    load_routes()
    for coro in (kafka_to_redis(), redis_to_websockets()):
        task = asyncio.create_task(coro)
        _background_tasks.add(task)
        task.add_done_callback(_background_tasks.discard)
        task.add_done_callback(_log_if_failed)


@app.get("/api/routes")
async def get_routes():
    return load_routes()


@app.get("/api/stats")
async def get_stats():
    now = time.time()
    recent = [t for t in _event_timestamps if now - t <= 5]
    events_per_sec = len(recent) / 5 if recent else 0.0
    return {
        "active_vehicles": len(_latest_by_vehicle),
        "events_per_sec": round(events_per_sec, 1),
        "connected_clients": len(_websocket_clients),
    }


@app.get("/api/snapshot")
async def get_snapshot():
    """Full current state - used when a client first connects, before the
    incremental WebSocket stream takes over."""
    return list(_latest_by_vehicle.values())


@app.websocket("/ws/vehicles")
async def ws_vehicles(websocket: WebSocket) -> None:
    await websocket.accept()
    _websocket_clients.add(websocket)
    try:
        # Send current snapshot immediately so the map isn't empty on connect
        await websocket.send_text(
            json.dumps({"type": "snapshot", "vehicles": list(_latest_by_vehicle.values())})
        )
        while True:
            # Keep the connection alive; client doesn't need to send anything
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        _websocket_clients.discard(websocket)
