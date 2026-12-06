// Roughly 200 km in each cardinal direction, leaving room to zoom out around the visitor and museum.
// Keep the area fixed: an incorrect API coordinate must never expand the map.
export const MUSEUM_BOUNDS = [
  [8.97645, 104.86],
  [12.57645, 108.54],
];
export const MUSEUM_CENTER = [10.77645, 106.7];
export const MUSEUM_MIN_ZOOM = 7;
export const MUSEUM_MAX_ZOOM = 22;
export const MUSEUM_FOCUS_ZOOM = 19.75;
export const MUSEUM_ZOOM_STEP = 0.25;
export const TILE_MAX_ZOOM = 19;

export function isInMuseum(artifact) {
  const [[south, west], [north, east]] = MUSEUM_BOUNDS;
  return artifact.lat >= south && artifact.lat <= north
    && artifact.lng >= west && artifact.lng <= east;
}
