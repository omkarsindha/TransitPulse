export type VehicleType = "bus" | "streetcar" | "subway";

export interface VehicleEvent {
  vehicle_id: string;
  route_id: string;
  line: string;
  name: string;
  type: VehicleType;
  color: string;
  lat: number;
  lon: number;
  bearing: number;
  ts: number;
}

export interface RouteRef {
  route_id: string;
  line: string;
  name: string;
  type: VehicleType;
  color: string;
  paths: [number, number][][];
}

export interface Stats {
  active_vehicles: number;
  events_per_sec: number;
  connected_clients: number;
}
