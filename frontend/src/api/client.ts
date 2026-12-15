// API client and types

export interface Location {
  label: string;
  lat: number;
  lon: number;
  timezone?: string;
  accuracy?: number;
  country?: string;
  state?: string;
}

export interface Checkpoint {
  lat: number;
  lon: number;
  mile: number;
  eta: string;
  eta_timezone: string;
  wind_mph: number | null;
  rain_in_hr: number | null;
  snow_in_hr: number | null;
  risk_level: "Low" | "Moderate" | "High" | "Severe" | "No Travel" | "Unknown";
  risk_reasons: string[];
}

export interface Route {
  directions: { index: number; text: string }[];
  id: string;
  label: string;
  distance_miles: number;
  duration_hours: number;
  arrival_at: string;
  arrival_timezone: string;
  low_miles: number;
  moderate_miles: number;
  high_miles: number;
  severe_miles: number;
  no_travel_miles: number;
  weighted_risk_avg: number;
  is_eligible: boolean;
  eligibility_reason: string | null;
  checkpoints: Checkpoint[];
  geometry: {
    type: "LineString";
    coordinates: [number, number][];
  };
}

export interface TripPlan {
  plan_id: string;
  data_source: "live";
  forecast_issued_at: string | null;
  routes: Route[];
  recommended_route_id: string | null;
  recommendation_reason: string | null;
  warnings: string[];
}

export interface LocationSearchResult {
  candidates: Location[];
}

export interface HealthStatus {
  status: string;
  service: string;
}

export type Trip = {
  origin: Location;
  destination: Location;
  departure_at: string;
  departure_timezone: string;
  load_lb: number;
  interval_miles: number;
};
export type User = { username: string; staff: boolean };
export type Saved = { id: number; name: string; inputs: Trip };
export type Point = Pick<
  Checkpoint,
  "lat" | "lon" | "risk_level" | "wind_mph" | "rain_in_hr" | "snow_in_hr"
>;
export type Frames = {
  reference_time: string;
  total: number;
  hourly_data: { hour: number; points: Point[] }[];
};
export async function api<T>(
  path: string,
  data?: unknown,
  method = data ? "POST" : "GET",
  signal?: AbortSignal,
): Promise<T> {
  const csrf =
    document.cookie
      .split("; ")
      .find((x) => x.startsWith("csrftoken="))
      ?.slice(10) || "";
  const res = await fetch("/api/" + path, {
    method,
    signal,
    headers: { "Content-Type": "application/json", "X-CSRFToken": csrf },
    body: data ? JSON.stringify(data) : undefined,
  });
  if (res.status === 401 || res.status === 403)
    window.dispatchEvent(new Event("check-account"));
  const body = await res.json().catch(() => null);
  if (!res.ok || !body)
    throw Error(
      body?.error ||
        body?.detail ||
        Object.values(body || {}).flat()[0] ||
        "Service unavailable. Please retry.",
    );
  return body;
}
export const distance = (m: number, metric: boolean) =>
  (m * (metric ? 1.609344 : 1)).toLocaleString("en-US", {
    maximumFractionDigits: m < 10 ? 1 : 0,
  }) + (metric ? " km" : " mi");
export const duration = (hours: number) =>
  Math.floor(Math.round(hours * 60) / 60) +
  "h " +
  (Math.round(hours * 60) % 60) +
  "m";
export const local = (iso: string, zone: string) =>
  new Date(iso).toLocaleString("en-GB", {
    timeZone: zone,
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    timeZoneName: "short",
  });
export const colors: Record<string, string> = {
  Low: "#079e87",
  Moderate: "#eaa207",
  High: "#fa7034",
  Severe: "#dc355a",
  "No Travel": "#741342",
  Unknown: "#87929e",
};
