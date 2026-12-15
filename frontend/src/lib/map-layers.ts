// MapLibre layer styles for RouteGuard

export const ROUTE_COLORS = {
  selected: '#55EBC5',      // Mint for selected route
  alternative: '#A78BFA',   // Lavender for alternatives
  origin: '#08776F',        // Ocean teal
  destination: '#073B46',   // Petrol
}

export const RISK_COLORS: Record<string, string> = {
  Low: '#22C55E',
  Moderate: '#F59E0B',
  High: '#F97316',
  Severe: '#EF4444',
  'No Travel': '#7F1D1D',
}

/**
 * Create route line layer style
 */
export function createRouteLayer(
  id: string,
  isSelected: boolean
): object {
  return {
    id,
    type: 'line',
    paint: {
      'line-color': isSelected ? ROUTE_COLORS.selected : ROUTE_COLORS.alternative,
      'line-width': isSelected ? 4 : 2,
      'line-opacity': isSelected ? 1 : 0.7,
    },
    layout: {
      'line-join': 'round',
      'line-cap': 'round',
    },
  }
}

/**
 * Create checkpoint circle layer style
 */
export function createCheckpointLayer(
  id: string
): object {
  return {
    id,
    type: 'circle',
    paint: {
      'circle-radius': 8,
      'circle-color': ['coalesce', ['get', 'risk_color'], '#22C55E'],
      'circle-stroke-width': 2,
      'circle-stroke-color': '#ffffff',
    },
  }
}

/**
 * Create heatmap layer for weather
 */
export function createHeatmapLayer(id: string): object {
  return {
    id,
    type: 'heatmap',
    paint: {
      'heatmap-weight': ['interpolate',
        ['linear'],
        ['get', 'risk_value'],
        0, 0,
        4, 1
      ],
      'heatmap-intensity': ['interpolate',
        ['linear'],
        ['zoom'],
        0, 1,
        9, 3
      ],
      'heatmap-color': [
        'interpolate',
        ['linear'],
        ['heatmap-density'],
        0, 'rgba(34, 197, 94, 0)',      // Low (green, transparent)
        0.25, 'rgba(34, 197, 94, 0.5)',  // Low
        0.5, 'rgba(245, 158, 11, 0.7)',  // Moderate (amber)
        0.75, 'rgba(249, 115, 22, 0.8)', // High (orange)
        1, 'rgba(239, 68, 68, 0.9)',     // Severe (red)
      ],
      'heatmap-radius': ['interpolate',
        ['linear'],
        ['zoom'],
        0, 20,
        9, 40
      ],
      'heatmap-opacity': 0.6,
    },
  }
}
