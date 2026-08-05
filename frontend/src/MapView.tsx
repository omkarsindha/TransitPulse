import { useEffect, useMemo, useRef } from "react";
import maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { MapboxOverlay } from "@deck.gl/mapbox";
import { PathLayer } from "@deck.gl/layers";
import { ScenegraphLayer } from "@deck.gl/mesh-layers";
import { GLTFLoader } from "@loaders.gl/gltf";
import { RouteRef, VehicleEvent, VehicleType } from "./types";
import { INITIAL_VIEW_STATE, MODEL_URL_BY_TYPE, SIZE_SCALE_BY_TYPE } from "./config";
import { hexToRgb } from "./hexToRgb";

interface RoutePath {
  route_id: string;
  line: string;
  type: VehicleType;
  color: string;
  path: [number, number][];
}

interface Props {
  vehicles: VehicleEvent[];
  activeTypes: Set<VehicleType>;
  routes: RouteRef[];
  showRoutes: boolean;
}

export default function MapView({ vehicles, activeTypes, routes, showRoutes }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const overlayRef = useRef<MapboxOverlay | null>(null);

  useEffect(() => {
    if (!containerRef.current) return;

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: "https://tiles.openfreemap.org/styles/liberty",
      center: [INITIAL_VIEW_STATE.longitude, INITIAL_VIEW_STATE.latitude],
      zoom: INITIAL_VIEW_STATE.zoom,
      pitch: INITIAL_VIEW_STATE.pitch,
      bearing: INITIAL_VIEW_STATE.bearing,
      antialias: true,
    });
    mapRef.current = map;

    const overlay = new MapboxOverlay({ interleaved: true, layers: [] });
    map.addControl(overlay as unknown as maplibregl.IControl);
    overlayRef.current = overlay;

    map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), "top-right");

    // The container can be measured at 0x0 by MapLibre if the map is
    // constructed before layout has settled (common with React + flex/absolute
    // parents). Force a resize whenever the container's actual size changes.
    const resizeObserver = new ResizeObserver(() => map.resize());
    resizeObserver.observe(containerRef.current);
    map.once("load", () => map.resize());

    return () => {
      resizeObserver.disconnect();
      map.remove();
    };
  }, []);

  // Flatten each route's (possibly multiple) shapes into individual paths,
  // in deck.gl's [lng, lat] order.
  const routePaths: RoutePath[] = useMemo(() => {
    const out: RoutePath[] = [];
    for (const r of routes) {
      for (const path of r.paths) {
        out.push({
          route_id: r.route_id,
          line: r.line,
          type: r.type,
          color: r.color,
          path: path.map(([lat, lon]) => [lon, lat]),
        });
      }
    }
    return out;
  }, [routes]);

  useEffect(() => {
    if (!overlayRef.current) return;
    const filteredVehicles = vehicles.filter((v) => activeTypes.has(v.type));
    const filteredRoutes = routePaths.filter((r) => activeTypes.has(r.type));

    const layers = [];

    if (showRoutes) {
      layers.push(
        new PathLayer<RoutePath>({
          id: "routes",
          data: filteredRoutes,
          getPath: (d) => d.path,
          getColor: (d) => [...hexToRgb(d.color), 140] as [number, number, number, number],
          getWidth: (d) => (d.type === "subway" ? 8 : d.type === "streetcar" ? 5 : 3),
          widthUnits: "pixels",
          widthMinPixels: 1.5,
          capRounded: true,
          jointRounded: true,
          // Small nudge to avoid z-fighting with the flat ground/road surface
          // directly beneath the path. -5000 (the old value) biased the depth
          // so aggressively that the lines passed the depth test even against
          // 3D buildings in front of them, making routes "shine through" walls.
          getPolygonOffset: () => [0, -2],
        })
      );
    }

    // ScenegraphLayer's `scenegraph` prop loads a single model for the whole
    // layer (it is NOT a per-row accessor like getPosition/getColor) - so a
    // separate layer instance is needed per vehicle type/model.
    for (const type of ["bus", "streetcar", "subway"] as VehicleType[]) {
      if (!activeTypes.has(type)) continue;
      const typeVehicles = filteredVehicles.filter((v) => v.type === type);

      layers.push(
        new ScenegraphLayer<VehicleEvent>({
          id: `vehicles-3d-${type}`,
          data: typeVehicles,
          scenegraph: MODEL_URL_BY_TYPE[type],
          loaders: [GLTFLoader],
          getPosition: (d) => [d.lon, d.lat],
          // Standard deck.gl ScenegraphLayer convention: yaw = -bearing to turn
          // compass heading into the model's facing direction, roll = 90 to
          // account for the glTF Y-up -> deck.gl Z-up axis convention.
          getOrientation: (d) => [0, -d.bearing, 90],
          sizeScale: SIZE_SCALE_BY_TYPE[type] ?? 4,
          getColor: (d) => [...hexToRgb(d.color), 255] as [number, number, number, number],
          sizeMinPixels: 8,
          sizeMaxPixels: 90,
          pickable: true,
          _lighting: "pbr",
          transitions: {
            getPosition: { duration: 900, easing: (t: number) => t },
            getOrientation: { duration: 900, easing: (t: number) => t },
          },
        })
      );
    }

    overlayRef.current.setProps({ layers });
  }, [vehicles, activeTypes, routePaths, showRoutes]);

  return <div ref={containerRef} style={{ position: "absolute", inset: 0 }} />;
}
