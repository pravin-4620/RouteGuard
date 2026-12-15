import { CloudSun, Eye, EyeOff } from "lucide-react";
import { colors, local, type Frames, type Point } from "../api/client";
export default function Forecast({
  data,
  zone,
  hour,
  set,
  visible,
  toggle,
  error,
  points,
  metric,
  eta,
  reset,
}: {
  data?: Frames;
  zone: string;
  hour: number;
  set: (n: number) => void;
  visible: boolean;
  toggle: () => void;
  error: boolean;
  points: Point[];
  metric: boolean;
  eta: boolean;
  reset: () => void;
}) {
  const n = data?.hourly_data[hour]?.points.length || 0;
  const available = points.filter((p) => p.risk_level !== "Unknown");
  const worst = available.reduce<Point | undefined>(
    (a, p) =>
      !a ||
      Object.keys(colors).indexOf(p.risk_level) >
        Object.keys(colors).indexOf(a.risk_level)
        ? p
        : a,
    undefined,
  );
  const max = (
    field: "wind_mph" | "rain_in_hr" | "snow_in_hr",
    factor: number,
  ) => +(Math.max(...available.map((p) => p[field] ?? 0)) * factor).toFixed(2);
  return (
    <section className="timeline">
      <div className="row">
        <strong>
          <CloudSun />
          Weather risk
        </strong>
        <small>
          {error
            ? "Forecast unavailable"
            : !data
              ? "Loading…"
              : !n
                ? "No coverage"
                : local(
                    new Date(
                      Date.parse(data.reference_time) + hour * 3600000,
                    ).toISOString(),
                    zone,
                  ) + (n < data.total ? " · Partial" : "")}
        </small>
        <button
          aria-label="Toggle heatmap"
          aria-pressed={visible}
          onClick={toggle}
        >
          {visible ? <Eye /> : <EyeOff />}
        </button>
      </div>
      {visible && (
        <>
          <div className="readings">
            <b>{worst?.risk_level || "Unknown"} peak</b>
            {worst && (
              <>
                <span>
                  Wind {max("wind_mph", metric ? 1.609344 : 1)}{" "}
                  {metric ? "km/h" : "mph"}
                </span>
                <span>
                  Rain {max("rain_in_hr", metric ? 25.4 : 1)}{" "}
                  {metric ? "mm/h" : "in/h"}
                </span>
                <span>
                  Snow {max("snow_in_hr", metric ? 25.4 : 1)}{" "}
                  {metric ? "mm/h" : "in/h"}
                </span>
              </>
            )}
          </div>
          <input
            aria-label="Forecast hour"
            type="range"
            min={0}
            max={48}
            value={hour}
            disabled={!data}
            onChange={(e) => set(+e.target.value)}
          />
          <div className="row ticks">
            {[0, 12, 24, 36, 48].map((h) => (
              <button key={h} onClick={() => set(h)}>
                {h ? "+" + h + "h" : "Departure"}
              </button>
            ))}
          </div>
          <div className="legend">
            {Object.entries(colors)
              .slice(0, 5)
              .map(([k, c]) => (
                <span key={k}>
                  <i style={{ background: c }} />
                  {k}
                </span>
              ))}
          </div>
          <div className="row caption">
            <small>
              {eta
                ? "Dots show arrival risk · Heat shows selected hour"
                : "Preview +" + hour + "h · Route ranking uses arrival times"}
            </small>
            <button onClick={eta ? () => set(hour) : reset}>
              {eta ? "Sync dots" : "Show ETAs"}
            </button>
          </div>
        </>
      )}
    </section>
  );
}
