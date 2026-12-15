import { ArrowLeft, Bookmark, Check, ChevronRight } from "lucide-react";
import {
  colors,
  distance,
  duration,
  local,
  type TripPlan,
  type Checkpoint,
} from "../api/client";
function explain(plan: TripPlan, metric: boolean) {
  const winner = plan.routes.find((r) => r.id === plan.recommended_route_id);
  if (!winner) return plan.recommendation_reason;
  const rivals = plan.routes.filter((r) => r.is_eligible && r.id !== winner.id);
  if (!rivals.length)
    return plan.routes.length === 1
      ? "Only one route was returned. It meets the weather and coverage rules."
      : winner.label +
          " is the only option with complete forecasts and no travel restrictions.";
  const other = rivals.sort(
    (a, b) =>
      a.severe_miles - b.severe_miles ||
      a.high_miles - b.high_miles ||
      a.weighted_risk_avg - b.weighted_risk_avg ||
      a.duration_hours - b.duration_hours,
  )[0];
  const minutes =
    Math.round(60 * winner.duration_hours) -
    Math.round(60 * other.duration_hours);
  const time =
    minutes === 0
      ? "Travel times are within a minute."
      : Math.abs(minutes) + " min " + (minutes < 0 ? "faster." : "longer.");
  const severe = other.severe_miles - winner.severe_miles,
    high = other.high_miles - winner.high_miles;
  const difference =
    severe > 0
      ? distance(severe, metric) + " less severe exposure"
      : high > 0
        ? distance(high, metric) +
          " less high-risk travel at equal severe exposure"
        : other.weighted_risk_avg > winner.weighted_risk_avg
          ? "Lower distance-weighted risk at equal severe and high exposure"
          : "Tied on severe exposure, high exposure and average risk";
  return winner.label + " vs " + other.label + " · " + difference + ". " + time;
}
export default function Results({
  plan,
  dots,
  id,
  select,
  metric,
  edit,
  save,
  inspect,
}: {
  plan: TripPlan;
  dots: Checkpoint[];
  id: string;
  select: (id: string) => void;
  metric: boolean;
  edit: () => void;
  save: () => void;
  inspect: (c: Checkpoint) => void;
}) {
  const selected = plan.routes.find((r) => r.id === id)!;
  return (
    <>
      <div className="row">
        <button onClick={edit}>
          <ArrowLeft />
          Edit trip
        </button>
        <button className="pill" onClick={save}>
          <Bookmark />
          Save trip
        </button>
      </div>
      <h1>
        {plan.routes.length} route{plan.routes.length === 1 ? "" : "s"} found
      </h1>
      <div className="why">
        <strong>
          {plan.recommended_route_id ? "Why this route?" : "No eligible route"}
        </strong>
        {explain(plan, metric)}
      </div>
      <div className="compareTitle">Exposure at estimated arrival times</div>
      {plan.warnings.map((w) => (
        <small key={w}>{w}</small>
      ))}
      {plan.routes.map((r) => {
        const values = [
          r.low_miles,
          r.moderate_miles,
          r.high_miles,
          r.severe_miles,
          r.no_travel_miles,
        ];
        const missing = r.checkpoints.some((c) => c.risk_level === "Unknown");
        return (
          <button
            className="card"
            aria-pressed={r.id === id}
            key={r.id}
            onClick={() => select(r.id)}
          >
            <span className="row">
              <strong>{r.label}</strong>
              {plan.recommended_route_id === r.id && (
                <b>
                  <Check />
                  Recommended
                </b>
              )}
            </span>
            <span className="row">
              <em>{duration(r.duration_hours)}</em>
              {distance(r.distance_miles, metric)}
            </span>
            <small>Arrival · {local(r.arrival_at, r.arrival_timezone)}</small>
            <span className="bar">
              {values.map((v, i) => (
                <i
                  key={i}
                  title={Object.keys(colors)[i] + " " + distance(v, metric)}
                  style={{
                    width: (v / r.distance_miles) * 100 + "%",
                    background: Object.values(colors)[i],
                  }}
                />
              ))}
            </span>
            <span className="riskGrid">
              {values.map((v, i) => {
                const label = Object.keys(colors)[i];
                if (i === 4 && !v) return null;
                return (
                  <span key={label}>
                    <i style={{ background: colors[label] }} />
                    {label}
                    <strong>{distance(v, metric)}</strong>
                  </span>
                );
              })}
              {missing && (
                <span>
                  <i style={{ background: colors.Unknown }} />
                  Unknown
                  <strong>
                    {distance(
                      Math.max(
                        0,
                        r.distance_miles - values.reduce((a, b) => a + b, 0),
                      ),
                      metric,
                    )}
                  </strong>
                </span>
              )}
            </span>
            {r.eligibility_reason && (
              <small className="restricted">{r.eligibility_reason}</small>
            )}
          </button>
        );
      })}
      <h3>Checkpoints · {selected.label}</h3>
      {dots.map((c, i) => (
        <button className="row stop" key={i} onClick={() => inspect(c)}>
          <i style={{ background: colors[c.risk_level] }} />
          {distance(c.mile, metric)}
          <span>{c.risk_level}</span>
          <ChevronRight />
        </button>
      ))}
    </>
  );
}
