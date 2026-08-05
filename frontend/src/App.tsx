import { useEffect, useRef, useState } from "react";
import MapView from "./MapView";
import Sidebar from "./Sidebar";
import { VehicleEvent, VehicleType, Stats, RouteRef } from "./types";
import { API_BASE, WS_URL } from "./config";
import "./App.css";

const ALL_TYPES: VehicleType[] = ["bus", "streetcar", "subway"];
const FLUSH_INTERVAL_MS = 250;

export default function App() {
  const [vehicles, setVehicles] = useState<VehicleEvent[]>([]);
  const [connected, setConnected] = useState(false);
  const [stats, setStats] = useState<Stats | null>(null);
  const [activeTypes, setActiveTypes] = useState<Set<VehicleType>>(new Set(ALL_TYPES));
  const [routes, setRoutes] = useState<RouteRef[]>([]);
  const [showRoutes, setShowRoutes] = useState(true);

  const latestRef = useRef<Map<string, VehicleEvent>>(new Map());

  // WebSocket connection with auto-reconnect
  useEffect(() => {
    let ws: WebSocket | null = null;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
    let cancelled = false;

    const connect = () => {
      ws = new WebSocket(WS_URL);

      ws.onopen = () => setConnected(true);
      ws.onclose = () => {
        setConnected(false);
        if (!cancelled) reconnectTimer = setTimeout(connect, 2000);
      };
      ws.onerror = () => ws?.close();

      ws.onmessage = (event) => {
        const msg = JSON.parse(event.data);
        if (msg.type === "snapshot") {
          for (const v of msg.vehicles as VehicleEvent[]) {
            latestRef.current.set(v.vehicle_id, v);
          }
        } else if (msg.type === "update") {
          const v = msg.vehicle as VehicleEvent;
          latestRef.current.set(v.vehicle_id, v);
        }
      };
    };

    connect();

    return () => {
      cancelled = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      ws?.close();
    };
  }, []);

  // Flush buffered updates into React state at a fixed rate, decoupling
  // render frequency from the raw per-vehicle message rate coming over WS.
  useEffect(() => {
    const id = setInterval(() => {
      setVehicles(Array.from(latestRef.current.values()));
    }, FLUSH_INTERVAL_MS);
    return () => clearInterval(id);
  }, []);

  // Route reference data (real TTC lines + geometry) - fetched once
  useEffect(() => {
    fetch(`${API_BASE}/api/routes`)
      .then((r) => r.json())
      .then(setRoutes)
      .catch(() => {});
  }, []);

  // Poll aggregate stats
  useEffect(() => {
    const fetchStats = () => {
      fetch(`${API_BASE}/api/stats`)
        .then((r) => r.json())
        .then(setStats)
        .catch(() => {});
    };
    fetchStats();
    const id = setInterval(fetchStats, 2000);
    return () => clearInterval(id);
  }, []);

  const toggleType = (t: VehicleType) => {
    setActiveTypes((prev) => {
      const next = new Set(prev);
      if (next.has(t)) next.delete(t);
      else next.add(t);
      return next;
    });
  };

  const visibleCount = vehicles.filter((v) => activeTypes.has(v.type)).length;

  return (
    <div className="app">
      <MapView
        vehicles={vehicles}
        activeTypes={activeTypes}
        routes={routes}
        showRoutes={showRoutes}
      />
      <Sidebar
        stats={stats}
        connected={connected}
        activeTypes={activeTypes}
        onToggleType={toggleType}
        showRoutes={showRoutes}
        onToggleShowRoutes={() => setShowRoutes((v) => !v)}
        visibleCount={visibleCount}
      />
    </div>
  );
}
