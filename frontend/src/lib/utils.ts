// Utility functions

/**
 * Format distance in miles
 */
export function formatMiles(miles: number): string {
  return `${miles.toFixed(0)} mi`
}

/**
 * Format duration in hours and minutes
 */
export function formatDuration(hours: number): string {
  const h = Math.floor(hours)
  const m = Math.round((hours - h) * 60)
  
  if (h === 0) return `${m} min`
  if (m === 0) return `${h} hr`
  return `${h} hr ${m} min`
}

/**
 * Format a date/time for display
 */
export function formatDateTime(isoString: string, timezone?: string): string {
  const date = new Date(isoString)
  
  return date.toLocaleString('en-US', {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
    timeZone: timezone,
  })
}

/**
 * Format time only
 */
export function formatTime(isoString: string, timezone?: string): string {
  const date = new Date(isoString)
  
  return date.toLocaleString('en-US', {
    hour: 'numeric',
    minute: '2-digit',
    timeZone: timezone,
  })
}

/**
 * Format time zone abbreviation
 */
export function formatTimezoneAbbrev(isoString: string, timezone?: string): string {
  const date = new Date(isoString)
  
  return date.toLocaleString('en-US', {
    timeZoneName: 'short',
    timeZone: timezone,
  }).split(' ').pop() || ''
}

/**
 * Get risk level CSS classes
 */
export function getRiskClasses(level: string): string {
  const classes: Record<string, string> = {
    'Low': 'bg-risk-low/20 text-green-800',
    'Moderate': 'bg-risk-moderate/20 text-amber-800',
    'High': 'bg-risk-high/20 text-orange-800',
    'Severe': 'bg-risk-severe/20 text-red-800',
    'No Travel': 'bg-risk-no-travel text-white',
  }
  return classes[level] || 'bg-ink/10 text-ink'
}

/**
 * Get risk bar segment color
 */
export function getRiskColor(level: string): string {
  const colors: Record<string, string> = {
    'Low': '#22C55E',
    'Moderate': '#F59E0B',
    'High': '#F97316',
    'Severe': '#EF4444',
    'No Travel': '#7F1D1D',
  }
  return colors[level] || '#6B7280'
}

/**
 * Calculate total risk miles
 */
export function getTotalRiskMiles(route: { 
  low_miles: number
  moderate_miles: number
  high_miles: number
  severe_miles: number
  no_travel_miles: number
}): number {
  return route.low_miles + route.moderate_miles + route.high_miles + 
         route.severe_miles + route.no_travel_miles
}

/**
 * Generate risk bar segments
 */
export function getRiskBarSegments(route: {
  low_miles: number
  moderate_miles: number
  high_miles: number
  severe_miles: number
  no_travel_miles: number
}): { level: string; width: number; color: string }[] {
  const total = getTotalRiskMiles(route)
  if (total === 0) return []
  
  return [
    { level: 'Low', width: (route.low_miles / total) * 100, color: '#22C55E' },
    { level: 'Moderate', width: (route.moderate_miles / total) * 100, color: '#F59E0B' },
    { level: 'High', width: (route.high_miles / total) * 100, color: '#F97316' },
    { level: 'Severe', width: (route.severe_miles / total) * 100, color: '#EF4444' },
    { level: 'No Travel', width: (route.no_travel_miles / total) * 100, color: '#7F1D1D' },
  ].filter(seg => seg.width > 0)
}

/**
 * Format wind speed
 */
export function formatWind(mph: number | null): string {
  if (mph === null) return 'N/A'
  return `${mph.toFixed(0)} mph`
}

/**
 * Format rain rate
 */
export function formatRain(inchesPerHr: number | null): string {
  if (inchesPerHr === null) return 'N/A'
  return `${inchesPerHr.toFixed(2)} in/hr`
}

/**
 * Format snow rate
 */
export function formatSnow(inchesPerHr: number | null): string {
  if (inchesPerHr === null) return 'N/A'
  return `${inchesPerHr.toFixed(1)} in/hr`
}

/**
 * Format cargo weight
 */
export function formatWeight(lb: number): string {
  if (lb >= 1000) {
    return `${(lb / 1000).toFixed(0)}k lb`
  }
  return `${lb} lb`
}
