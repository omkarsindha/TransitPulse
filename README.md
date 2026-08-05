# TransitPulse

A live, 3D map of Toronto with hundreds of buses, streetcars, and subway trains moving across real TTC routes in real time, all driven by Kafka.

I built this as a portfolio project to actually demonstrate distributed systems concepts instead of just listing them on a resume. It uses real TTC route data (real line numbers, real street and rail geometry, pulled straight from Toronto's open data GTFS feed), but the live vehicle positions are simulated on top of that real geometry rather than polled from a live transit API. That was a deliberate choice: hammering a real transit API with a few hundred simulated vehicles felt like a bad idea, and simulating the movement means I can dial the load up or down to demonstrate throughput without depending on anyone else's rate limits.

## What it actually does

Open the map and you'll see roughly 950 vehicles crawling along their real routes across the city, buses, streetcars, and subway trains, rendered as actual 3D models (not dots) on top of a 3D-extruded building basemap. You can filter by vehicle type and toggle route lines on or off. A sidebar shows live throughput stats pulled straight from the backend.

## How it's wired together

```
Toronto Open Data (GTFS static feed)
        |  one-time ingestion script
        v
routes.json (real routes, real geometry)
        |
        v
  simulator (producer)  --publishes-->  Kafka topic "vehicle-positions"
  ~950 simulated vehicles                (partitioned by route_id)
                                                |
                                                v
                                    api (FastAPI, Kafka consumer group
                                    "position-consumers")
                                                |
                                                v
                                          Redis pub/sub
                                                |
                                                v
                                  WebSocket, broadcast to every
                                  connected browser
                                                |
                                                v
                              React + MapLibre GL + deck.gl
                              (3D buildings, 3D vehicle models,
                              animated route lines)
```

The part I actually care about showing off here isn't the map, it's the plumbing behind it:

- **Kafka partitioning.** The `vehicle-positions` topic is partitioned by `route_id`, so per-route ordering is preserved while throughput can scale across partitions.
- **A real consumer group.** The API consumes under a shared `group_id` (`position-consumers`). Scale that service to more replicas and Kafka automatically splits the partitions across them, no code changes needed.
- **Kafka to Redis to WebSocket fan-out.** Each API replica republishes what it consumes onto a Redis pub/sub channel, and every replica's WebSocket layer subscribes to that same channel. A browser connected to any replica sees every vehicle, regardless of which replica actually consumed it from Kafka. This is the standard way to horizontally scale stateful WebSocket delivery behind a load balancer.
- **Client-side backpressure.** The frontend buffers incoming per-vehicle WebSocket messages and flushes them into React state on a fixed 250ms tick, so render rate doesn't get tied to the raw message rate (which spikes well past 500 events/sec).

## The stack

| Layer | Tech |
|---|---|
| Ingestion | Python, pandas, parses TTC's real GTFS static feed |
| Streaming | Apache Kafka (KRaft mode, no ZooKeeper) |
| Fan-out | Redis pub/sub |
| Backend | FastAPI, aiokafka, WebSockets |
| Frontend | React, TypeScript, MapLibre GL (3D buildings), deck.gl (3D vehicle models, route lines) |
| Observability | Kafka UI |
| Orchestration | Docker Compose |

## Running it

You need Docker Desktop.

```bash
docker compose up -d --build
```

Then open:

- Map: http://localhost:5173
- API docs: http://localhost:8000/docs
- Kafka UI (topics, partitions, consumer group lag): http://localhost:8085

If you want to regenerate `backend/ingestion/data/routes.json` from a fresh GTFS download (TTC updates the feed roughly every six weeks):

```bash
cd backend/ingestion
pip install -r requirements.txt
python parse_gtfs.py
```

## Turning up the load

The simulator's env vars in `docker-compose.yml` control how many vehicles run per route type and how often they report position. Turn these up if you want to demonstrate higher sustained Kafka throughput:

```yaml
VEHICLES_PER_BUS_ROUTE: "4"
VEHICLES_PER_STREETCAR_ROUTE: "6"
VEHICLES_PER_SUBWAY_ROUTE: "8"
TICK_SECONDS: "1"
```

With the defaults you get around 950 vehicles publishing once a second, so roughly 950 events/sec sustained through Kafka.

## About the 3D models

The bus, streetcar, and subway models are real, CC0-licensed glTF models from Kenney (kenney.nl). See `frontend/public/models/CREDITS.txt` for exact sources. One honest caveat: Kenney's free packs don't include a dedicated city bus model, so the bus uses a delivery van shape as a stand-in. The streetcar and subway use their real-world equivalents. If you want to swap in better models, just replace the `.glb` files in `frontend/public/models/`, no code changes needed as long as the folder structure and filenames stay the same (each model's texture is referenced by a relative path, so keep the model and its `Textures/colormap.png` together).

## Data source

Toronto Open Data, [TTC Routes and Schedules](https://open.toronto.ca/dataset/ttc-routes-and-schedules/) (GTFS format). Real route numbers, names, colors, and geometry come from this feed. Vehicle positions along those routes are simulated.


