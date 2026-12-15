import { useState, useEffect } from "react";
import {
  ArrowUp,
  CornerUpLeft,
  CornerUpRight,
  ArrowUpLeft,
  ArrowUpRight,
  Undo2,
  Flag,
  RotateCw,
  LocateFixed,
  Volume2,
  VolumeX,
  ListOrdered,
  X,
  Wind,
} from "lucide-react";
import { colors, distance, duration, type Route } from "../api/client";
import type { useGuidance } from "../hooks/useGuidance";

function maneuver(text: string) {
  if (/u-turn/i.test(text)) return Undo2;
  if (/roundabout/i.test(text)) return RotateCw;
  if (/arriv|destination/i.test(text)) return Flag;
  const slight = /bear|slight|keep|merge|exit/i.test(text);
  if (/\bleft\b/i.test(text)) return slight ? ArrowUpLeft : CornerUpLeft;
  if (/\bright\b/i.test(text)) return slight ? ArrowUpRight : CornerUpRight;
  return ArrowUp;
}

export default function Driving({
  nav,
  route,
  metric,
  checked,
}: {
  nav: ReturnType<typeof useGuidance>;
  route: Route;
  metric: boolean;
  checked: string;
}) {
  const [expanded, show] = useState(false);
  const [next, after] = nav.upcoming;
  const waiting = nav.problem || (!nav.fix ? nav.command : "");
  const text = next?.text || "Continue toward destination";
  const Arrow = waiting ? LocateFixed : maneuver(text);
  const Then = maneuver(after?.text || "");
  const risk = nav.ahead;
  const speed = nav.fix?.speed;
  const arrival =
    nav.etaSeconds === null
      ? null
      : new Date(Date.now() + nav.etaSeconds * 1000).toLocaleTimeString(
          "en-GB",
          {
            timeZone: route.arrival_timezone,
            hour: "2-digit",
            minute: "2-digit",
            timeZoneName: "short",
          },
        );
  useEffect(() => {
    let lock: WakeLockSentinel | undefined,
      disposed = false;
    async function keepAwake() {
      if (document.hidden || !navigator.wakeLock || (lock && !lock.released))
        return;
      try {
        lock = await navigator.wakeLock.request("screen");
        if (disposed) void lock.release();
      } catch {
        /* Device power settings may prevent a screen lock. */
      }
    }
    void keepAwake();
    document.addEventListener("visibilitychange", keepAwake);
    return () => {
      disposed = true;
      document.removeEventListener("visibilitychange", keepAwake);
      void lock?.release();
    };
  }, []);
  return (
    <>
      <section className="maneuver" aria-label="Next maneuver">
        <div className="instruction" aria-live="polite">
          <Arrow />
          <div>
            {!waiting && (
              <strong>
                {nav.metres < 30
                  ? "Now"
                  : nav.metres < 1000
                    ? Math.round(nav.metres * (metric ? 1 : 3.28084)) +
                      (metric ? " m" : " ft")
                    : distance(nav.metres / 1609.344, metric)}
              </strong>
            )}
            <div>{waiting || text}</div>
          </div>
        </div>
        {!nav.fix && nav.problem && (
          <div className="gpsActions">
            <button onClick={nav.retryGPS}>Retry GPS</button>
            <button onClick={nav.stop}>View route</button>
          </div>
        )}
        {after && !waiting && (
          <div className="subturn">
            Then <Then />
            <span>{after.text}</span>
          </div>
        )}
        {nav.blocked && <button onClick={nav.retry}>Retry</button>}
      </section>
      <section className="journey" aria-label="Trip progress">
        {nav.weatherError && (
          <div className="driveWarning" role="status">
            {nav.weatherError}
          </div>
        )}
        {nav.notice &&
          !nav.notice.startsWith("Device alerts enabled") &&
          nav.notice !== nav.blocked && (
            <button className="driveWarning" onClick={() => nav.message("")}>
              {nav.notice}
              <X />
            </button>
          )}
        {expanded && (
          <ol className="stepList">
            {nav.upcoming.slice(0, 12).map((d, i) => {
              const Step = maneuver(d.text);
              return (
                <li key={i}>
                  <Step />
                  {d.text}
                </li>
              );
            })}
          </ol>
        )}
        <div className="forecastStrip">
          <Wind />
          {risk && !nav.fix?.off ? (
            <>
              <i style={{ background: colors[risk.risk_level] }} />
              {risk.risk_level} risk{" "}
              {risk.wind_mph != null &&
                "· " +
                  Math.round(risk.wind_mph * (metric ? 1.609344 : 1)) +
                  (metric ? " km/h" : " mph")}
            </>
          ) : (
            "Checking route"
          )}
          <small title="Checks every 10 seconds">{checked}</small>
        </div>
        <div className="driveStats">
          <button className="exitDrive" onClick={nav.stop} aria-label="End">
            <X />
            End
          </button>
          <div>
            <strong>
              {arrival && !nav.problem ? duration(nav.etaSeconds! / 3600) : "—"}
            </strong>
            <div>
              {arrival && !nav.problem
                ? distance(nav.remaining, metric) + " · " + arrival
                : route.label}
            </div>
          </div>
          <button
            aria-label={nav.voice ? "Mute voice" : "Enable voice"}
            onClick={() => nav.mute(!nav.voice)}
          >
            {nav.voice ? <Volume2 /> : <VolumeX />}
          </button>
          <button
            aria-label={expanded ? "Hide turns" : "Upcoming turns"}
            aria-expanded={expanded}
            onClick={() => show(!expanded)}
          >
            <ListOrdered />
          </button>
        </div>
      </section>
      {speed != null && speed >= 0 && (
        <div className="speedReadout">
          {Math.round(speed * (metric ? 3.6 : 2.23694))}
          <small>{metric ? "km/h" : "mph"}</small>
        </div>
      )}
    </>
  );
}
