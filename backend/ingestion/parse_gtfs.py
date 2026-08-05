"""
Parses the TTC static GTFS feed (real routes, real bus/streetcar/subway numbers,
real road/rail geometry) into a compact routes.json reference file consumed by
the simulator and the API.

Source: Toronto Open Data - "TTC Routes and Schedules"
https://open.toronto.ca/dataset/ttc-routes-and-schedules/

Run once (or whenever the GTFS feed is refreshed):
    python parse_gtfs.py
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).parent / "data"
GTFS_DIR = DATA_DIR / "gtfs"
OUT_PATH = DATA_DIR / "routes.json"

# GTFS route_type -> our vehicle category
ROUTE_TYPE_MAP = {
    "0": "streetcar",
    "1": "subway",
    "3": "bus",
}

# Cap points per shape so the JSON stays small and animation stays smooth
MAX_SHAPE_POINTS = 300


def simplify(points: list[list[float]], max_points: int) -> list[list[float]]:
    if len(points) <= max_points:
        return points
    step = len(points) / max_points
    return [points[int(i * step)] for i in range(max_points)]


def main() -> None:
    print("Loading routes.txt ...")
    routes = pd.read_csv(GTFS_DIR / "routes.txt", dtype=str)
    routes = routes[routes["route_type"].isin(ROUTE_TYPE_MAP)]

    print("Loading trips.txt ...")
    trips = pd.read_csv(
        GTFS_DIR / "trips.txt",
        dtype=str,
        usecols=["route_id", "trip_id", "shape_id", "direction_id"],
    )

    print("Loading shapes.txt (large file, this takes a bit) ...")
    shapes = pd.read_csv(
        GTFS_DIR / "shapes.txt",
        dtype={"shape_id": str, "shape_pt_sequence": int},
    )
    shapes = shapes.sort_values(["shape_id", "shape_pt_sequence"])

    # One representative shape per (route_id, direction) = the longest shape,
    # which is almost always the full end-to-end path for that direction.
    shape_lengths = shapes.groupby("shape_id").size().rename("n_points")
    trips = trips.merge(shape_lengths, left_on="shape_id", right_index=True, how="inner")
    trips = trips.sort_values("n_points", ascending=False)
    best_shapes = (
        trips.drop_duplicates(subset=["route_id", "direction_id"])
        [["route_id", "direction_id", "shape_id"]]
    )

    shapes_by_id: dict[str, list[list[float]]] = {}
    needed_ids = set(best_shapes["shape_id"])
    for shape_id, grp in shapes.groupby("shape_id"):
        if shape_id not in needed_ids:
            continue
        pts = grp[["shape_pt_lat", "shape_pt_lon"]].values.tolist()
        shapes_by_id[shape_id] = simplify(pts, MAX_SHAPE_POINTS)

    print(f"Building route reference for {len(routes)} routes ...")
    out = []
    for _, r in routes.iterrows():
        route_id = r["route_id"]
        route_shapes = best_shapes[best_shapes["route_id"] == route_id]
        paths = []
        for _, rs in route_shapes.iterrows():
            pts = shapes_by_id.get(rs["shape_id"])
            if pts and len(pts) >= 2:
                paths.append(pts)
        if not paths:
            continue
        out.append(
            {
                "route_id": route_id,
                "line": r["route_short_name"],
                "name": r["route_long_name"],
                "type": ROUTE_TYPE_MAP[r["route_type"]],
                "color": f"#{r['route_color']}" if pd.notna(r["route_color"]) else "#FFFFFF",
                "paths": paths,
            }
        )

    OUT_PATH.write_text(json.dumps(out))
    n_bus = sum(1 for x in out if x["type"] == "bus")
    n_car = sum(1 for x in out if x["type"] == "streetcar")
    n_sub = sum(1 for x in out if x["type"] == "subway")
    print(f"Wrote {OUT_PATH} - {len(out)} routes (bus={n_bus}, streetcar={n_car}, subway={n_sub})")


if __name__ == "__main__":
    main()
