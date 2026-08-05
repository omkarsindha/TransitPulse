"""
Vehicle position simulator.

Loads real TTC route geometry (routes.json, produced by ingestion/parse_gtfs.py
from Toronto Open Data's GTFS feed) and spawns simulated vehicles that travel
back and forth along each route's real path, publishing position updates to
Kafka. This avoids hammering any live transit API with polling requests while
still using 100% real route numbers, names, colors, and street/rail geometry.

Throughput (and therefore the Kafka partitioning/consumer-group story) is
controlled entirely by env vars, so it's easy to dial up to thousands of
vehicles for a load-testing demo.
"""
from __future__ import annotations

import asyncio
import json
import math
import os
import random
import time
from dataclasses import dataclass, field

from aiokafka import AIOKafkaProducer

ROUTES_PATH = os.environ.get("ROUTES_PATH", "/app/routes.json")
BOOTSTRAP_SERVERS = os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
TOPIC = os.environ.get("VEHICLE_TOPIC", "vehicle-positions")
TICK_SECONDS = float(os.environ.get("TICK_SECONDS", "1"))

VEHICLES_PER_TYPE = {
    "bus": int(os.environ.get("VEHICLES_PER_BUS_ROUTE", "4")),
    "streetcar": int(os.environ.get("VEHICLES_PER_STREETCAR_ROUTE", "6")),
    "subway": int(os.environ.get("VEHICLES_PER_SUBWAY_ROUTE", "8")),
}

# Rough speed in "path points per tick" - streetcars/buses share roads so keep
# similar pace, subways are faster and have sparser shape points.
SPEED_RANGE = {
    "bus": (0.15, 0.35),
    "streetcar": (0.15, 0.30),
    "subway": (0.4, 0.7),
}


def bearing(a: list[float], b: list[float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, [a[0], a[1], b[0], b[1]])
    dlon = lon2 - lon1
    y = math.sin(dlon) * math.cos(lat2)
    x = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dlon)
    return (math.degrees(math.atan2(y, x)) + 360) % 360


@dataclass
class Vehicle:
    vehicle_id: str
    route_id: str
    line: str
    name: str
    type: str
    color: str
    path: list[list[float]]
    pos: float = field(default=0.0)
    direction: int = field(default=1)
    speed: float = field(default=0.2)

    def step(self) -> dict:
        self.pos += self.speed * self.direction
        last_idx = len(self.path) - 1
        if self.pos >= last_idx:
            self.pos = float(last_idx)
            self.direction = -1
        elif self.pos <= 0:
            self.pos = 0.0
            self.direction = 1

        i = int(self.pos)
        frac = self.pos - i
        a = self.path[i]
        b = self.path[min(i + 1, last_idx)]
        lat = a[0] + (b[0] - a[0]) * frac
        lon = a[1] + (b[1] - a[1]) * frac
        # bearing(a, b) is the path's forward direction, but when direction
        # is -1 the vehicle is actually travelling from b to a - reverse it,
        # otherwise vehicles on their "bounce back" leg face the wrong way.
        if a != b:
            heading = bearing(a, b) if self.direction > 0 else bearing(b, a)
        else:
            heading = 0.0

        return {
            "vehicle_id": self.vehicle_id,
            "route_id": self.route_id,
            "line": self.line,
            "name": self.name,
            "type": self.type,
            "color": self.color,
            "lat": round(lat, 6),
            "lon": round(lon, 6),
            "bearing": round(heading, 1),
            "ts": time.time(),
        }


def load_vehicles() -> list[Vehicle]:
    with open(ROUTES_PATH, "r", encoding="utf-8") as f:
        routes = json.load(f)

    vehicles: list[Vehicle] = []
    for route in routes:
        vtype = route["type"]
        n = VEHICLES_PER_TYPE.get(vtype, 2)
        lo, hi = SPEED_RANGE.get(vtype, (0.15, 0.3))
        for i in range(n):
            path = random.choice(route["paths"])
            if len(path) < 2:
                continue
            start_pos = random.uniform(0, len(path) - 1)
            vehicles.append(
                Vehicle(
                    vehicle_id=f"{route['route_id']}-{i}",
                    route_id=route["route_id"],
                    line=route["line"],
                    name=route["name"],
                    type=vtype,
                    color=route["color"],
                    path=path,
                    pos=start_pos,
                    direction=random.choice([-1, 1]),
                    speed=random.uniform(lo, hi),
                )
            )
    return vehicles


async def main() -> None:
    vehicles = load_vehicles()
    print(f"Loaded {len(vehicles)} simulated vehicles across real TTC routes")

    producer = AIOKafkaProducer(
        bootstrap_servers=BOOTSTRAP_SERVERS,
        value_serializer=lambda v: json.dumps(v).encode("utf-8"),
        key_serializer=lambda k: k.encode("utf-8"),
        linger_ms=20,
    )

    for attempt in range(30):
        try:
            await producer.start()
            break
        except Exception as e:  # broker not ready yet
            print(f"Kafka not ready ({e}), retrying ({attempt + 1}/30) ...")
            await asyncio.sleep(2)
    else:
        raise RuntimeError("Could not connect to Kafka")

    print(f"Publishing to topic '{TOPIC}' every {TICK_SECONDS}s ...")
    sent = 0
    last_report = time.time()
    try:
        while True:
            tick_start = time.time()
            for v in vehicles:
                event = v.step()
                await producer.send(TOPIC, key=v.route_id, value=event)
                sent += 1

            if time.time() - last_report >= 10:
                rate = sent / (time.time() - last_report)
                print(f"~{rate:.0f} events/sec ({len(vehicles)} vehicles)")
                sent = 0
                last_report = time.time()

            elapsed = time.time() - tick_start
            await asyncio.sleep(max(0.0, TICK_SECONDS - elapsed))
    finally:
        await producer.stop()


if __name__ == "__main__":
    asyncio.run(main())
