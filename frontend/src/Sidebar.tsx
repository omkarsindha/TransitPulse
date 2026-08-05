import { VehicleType, Stats } from "./types";
import { TYPE_COLOR } from "./config";

interface Props {
  stats: Stats | null;
  connected: boolean;
  activeTypes: Set<VehicleType>;
  onToggleType: (t: VehicleType) => void;
  showRoutes: boolean;
  onToggleShowRoutes: () => void;
  visibleCount: number;
}

const TYPE_LABELS: Record<VehicleType, string> = {
  bus: "Bus",
  streetcar: "Streetcar",
  subway: "Subway",
};

function rgb(c: [number, number, number]) {
  return `rgb(${c[0]}, ${c[1]}, ${c[2]})`;
}

export default function Sidebar({
  stats,
  connected,
  activeTypes,
  onToggleType,
  showRoutes,
  onToggleShowRoutes,
  visibleCount,
}: Props) {
  return (
    <div className="sidebar">
      <h1>TransitPulse</h1>
      <p className="subtitle">
        Real TTC routes &amp; vehicle numbers, simulated live positions, streamed through Kafka.
      </p>

      <div className={`status ${connected ? "ok" : "bad"}`}>
        <span className="dot" /> {connected ? "Connected" : "Disconnected"}
      </div>

      <div className="stats">
        <div className="stat">
          <div className="value">{stats?.active_vehicles ?? "-"}</div>
          <div className="label">active vehicles</div>
        </div>
        <div className="stat">
          <div className="value">{stats?.events_per_sec ?? "-"}</div>
          <div className="label">events / sec</div>
        </div>
        <div className="stat">
          <div className="value">{visibleCount}</div>
          <div className="label">shown on map</div>
        </div>
      </div>

      <h2>Vehicle types</h2>
      <div className="legend">
        {(Object.keys(TYPE_LABELS) as VehicleType[]).map((t) => (
          <label key={t} className="legend-item">
            <input
              type="checkbox"
              checked={activeTypes.has(t)}
              onChange={() => onToggleType(t)}
            />
            <span className="swatch" style={{ background: rgb(TYPE_COLOR[t]) }} />
            {TYPE_LABELS[t]}
          </label>
        ))}
      </div>

      <label className="legend-item">
        <input type="checkbox" checked={showRoutes} onChange={onToggleShowRoutes} />
        Show route lines
      </label>

      <div className="footer">
        Data: Toronto Open Data, TTC Routes &amp; Schedules (GTFS). Positions are simulated
        along real route geometry to avoid hammering any live API.
      </div>
    </div>
  );
}
