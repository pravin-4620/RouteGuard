import { X } from "lucide-react";
import { colors, local, distance, type Checkpoint } from "../api/client";
export default function Details({
  c,
  metric,
  close,
}: {
  c: Checkpoint;
  metric: boolean;
  close: () => void;
}) {
  const val = (v: number | null, n: number, u: string) =>
    v === null ? "Unavailable" : +(v * n).toFixed(2) + " " + u;
  return (
    <div className="detail">
      <div className="row">
        <strong>Checkpoint · {distance(c.mile, metric)}</strong>
        <button aria-label="Close checkpoint" onClick={close}>
          <X />
        </button>
      </div>
      <b style={{ color: colors[c.risk_level] }}>{c.risk_level}</b>
      <p>{local(c.eta, c.eta_timezone)}</p>
      <p>
        Wind · {val(c.wind_mph, metric ? 1.609344 : 1, metric ? "km/h" : "mph")}
        <br />
        Rain · {val(c.rain_in_hr, metric ? 25.4 : 1, metric ? "mm/h" : "in/h")}
        <br />
        Snow · {val(c.snow_in_hr, metric ? 25.4 : 1, metric ? "mm/h" : "in/h")}
      </p>
      <small>{c.risk_reasons.join(" · ")}</small>
    </div>
  );
}
