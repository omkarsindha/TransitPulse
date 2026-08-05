const envBase = import.meta.env.VITE_API_BASE as string | undefined;

export const API_BASE = envBase || `http://${window.location.hostname}:8000`;
export const WS_URL = API_BASE.replace(/^http/, "ws") + "/ws/vehicles";

// Downtown Toronto - dense enough for the 3D building extrusion to look great
export const INITIAL_VIEW_STATE = {
  longitude: -79.3832,
  latitude: 43.6532,
  zoom: 15.3,
  pitch: 60,
  bearing: -17,
};

export const TYPE_COLOR: Record<string, [number, number, number]> = {
  bus: [255, 140, 0],
  streetcar: [0, 200, 255],
  subway: [255, 60, 90],
};

// CC0 models by Kenney (kenney.nl) - see /models/CREDITS.txt
// Each model references its texture atlas via a relative "Textures/colormap.png"
// path baked into the glTF, so each kit's model + texture must stay together
// in its own folder (car-kit's atlas != train-kit's atlas).
export const MODEL_URL_BY_TYPE: Record<string, string> = {
  bus: "/models/car-kit/bus.glb",
  streetcar: "/models/train-kit/streetcar.glb",
  subway: "/models/train-kit/subway.glb",
};

// Native model units aren't real-world meters for these kits, so each type
// gets its own tuned multiplier. Adjust here if a vehicle looks too
// big/small relative to the buildings once you eyeball it.
export const SIZE_SCALE_BY_TYPE: Record<string, number> = {
  bus: 4,
  streetcar: 4.5,
  subway: 5.5,
};
