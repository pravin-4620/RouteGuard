import { deviceOrigin } from "../lib/location";
import { useEffect, useMemo, useRef, useState } from "react";
import { api, distance, type Route, type TripPlan } from "../api/client";
type XY = [number, number];
type Fix = {
  stamp?: number;
  speed?: number | null;
  heading?: number | null;
  snapped?: XY;
  coord: XY;
  index: number;
  mile: number;
  off: boolean;
};
type Update = {
  routes: Route[];
  checked: string;
  recommended_route_id: string | null;
  recommendation_reason: string;
  events: { key: string; at: string; level: string; values: number[] }[];
};
const lengths = (path: XY[]) => {
  const miles = [0];
  for (let i = 1; i < path.length; i++) {
    const [x, y] = path[i],
      [a, b] = path[i - 1];
    miles.push(
      miles[i - 1] +
        69.09 * Math.hypot((x - a) * Math.cos((y * Math.PI) / 180), y - b),
    );
  }
  return miles;
};
function match(path: XY[], miles: number[], coord: XY): Fix {
  let snapped: XY = coord;
  let best = Infinity,
    index = 0,
    mile = 0;
  const cos = Math.cos((coord[1] * Math.PI) / 180);
  for (let i = 1; i < path.length; i++) {
    const x = (path[i - 1][0] - coord[0]) * cos,
      y = path[i - 1][1] - coord[1];
    const dx = (path[i][0] - path[i - 1][0]) * cos,
      dy = path[i][1] - path[i - 1][1];
    const t = Math.min(
      1,
      Math.max(0, -(x * dx + y * dy) / (dx * dx + dy * dy || 1)),
    );
    const d = Math.hypot(x + t * dx, y + t * dy);
    if (d < best) {
      best = d;
      snapped = [
        path[i - 1][0] + t * (path[i][0] - path[i - 1][0]),
        path[i - 1][1] + t * (path[i][1] - path[i - 1][1]),
      ];
      index = i - 1;
      mile = miles[index] + t * (miles[i] - miles[index]);
    }
  }
  return {
    coord,
    snapped: best * 111195 < 35 ? snapped : coord,
    index,
    mile,
    off: best * 111195 > 150,
  };
}
function say(text: string) {
  if (!("speechSynthesis" in window)) return;
  window.speechSynthesis.speak(new SpeechSynthesisUtterance(text));
}
function notify(text: string) {
  if (
    typeof Notification !== "undefined" &&
    Notification.permission === "granted"
  ) {
    const options = { body: text, tag: "route-weather" };
    if ("serviceWorker" in navigator) {
      void navigator.serviceWorker
        .getRegistration()
        .then((reg) => {
          if (reg?.active)
            return reg.showNotification("RouteGuard navigation", options);
          new Notification("RouteGuard navigation", options);
        })
        .catch(() => {});
    } else {
      try {
        new Notification("RouteGuard navigation", options);
      } catch {
        /* In-app warning stays visible */
      }
    }
  }
}
const severity = ["Low", "Moderate", "High", "Severe", "No Travel", "Unknown"];
export function useGuidance(
  plan: TripPlan | null,
  route: Route | undefined,
  metric: boolean,
  interval: number,
  replace: (p: TripPlan, at: XY) => void,
) {
  const [weatherError, setWeatherError] = useState("");
  const [coarse, approximate] = useState<{ coord: XY; radius: number }>();
  const [gpsRetry, retryGPS] = useState(0);
  const [active, start] = useState(false),
    [fix, locate] = useState<Fix>(),
    [notice, message] = useState(""),
    [problem, issue] = useState(""),
    [voice, mute] = useState(true),
    [update, save] = useState<Update>(),
    [enabled, enable] = useState(false);

  const [rerouting, busy] = useState(false),
    [blocked, block] = useState(""),
    [retry, tick] = useState(0);
  const pending = useRef<AbortController | null>(null),
    adopted = useRef(""),
    cooldown = useRef(0);
  const offSince = useRef(0);
  const reached = useRef(0),
    joined = useRef(false);
  function cancelRequest() {
    pending.current?.abort();
    pending.current = null;
    busy(false);
  }
  function priority(text: string) {
    window.speechSynthesis?.cancel();
    alertUser(text);
  }
  const spoken = useRef(""),
    seen = useRef(new Set<string>());

  const path = route?.geometry.coordinates;
  const miles = useMemo(() => lengths(path || []), [path]);
  const current = useRef({ fix, voice, enabled, route, metric });
  current.current = { fix, voice, enabled, route, metric };
  function alertUser(text: string) {
    message(text);
    if (current.current.voice && (active || current.current.enabled)) say(text);
    if (active || current.current.enabled) notify(text);
  }
  async function allow() {
    if (enabled) {
      enable(false);
      message("Only in-app notices enabled.");
      return;
    }
    enable(true);
    if ("serviceWorker" in navigator)
      void navigator.serviceWorker.register("/route-alerts.js").catch(() => {});
    if (
      typeof Notification !== "undefined" &&
      Notification.permission === "default"
    )
      await Notification.requestPermission().catch(() => {});
    message(
      typeof Notification !== "undefined" &&
        Notification.permission === "granted"
        ? "Device alerts enabled while this trip is open."
        : "In-app alerts on. Device notifications are unavailable or blocked.",
    );
  }
  useEffect(() => {
    if (!voice) window.speechSynthesis?.cancel();
  }, [voice]);
  function stop() {
    cancelRequest();
    block("");
    cooldown.current = 0;
    offSince.current = 0;
    adopted.current = "";
    start(false);
    approximate(undefined);
    locate(undefined);
    issue("");
    spoken.current = "";
    window.speechSynthesis?.cancel();
  }
  function begin() {
    if (!navigator.geolocation) {
      issue("Location unavailable. Use HTTPS or localhost.");
      return;
    }
    if (!enabled) void allow();
    if (voice) say("Starting guidance. Waiting for location.");
    start(true);
  }
  const identity = plan?.plan_id + ":" + route?.id;
  useEffect(() => {
    if (adopted.current === identity) {
      adopted.current = "";
      spoken.current = "";
      offSince.current = 0;
      issue("");
    } else {
      stop();
      message("");
    }
    save(undefined);
    seen.current.clear();
  }, [identity]);
  useEffect(() => {
    if (!active || !path) return;
    let live = true;
    const watch = navigator.geolocation.watchPosition(
      ({ coords, timestamp }) => {
        if (!live) return;
        if (Date.now() - timestamp > 20000) {
          approximate(undefined);
          locate(undefined);
          issue("Location outdated. Retry GPS or view the route.");
          return;
        }
        if (coords.accuracy > 75) {
          approximate({
            coord: [coords.longitude, coords.latitude],
            radius: coords.accuracy,
          });
          locate(undefined);
          issue(
            "Approximate location · ±" +
              Math.ceil(coords.accuracy) +
              " m. Turns paused until GPS improves.",
          );
          return;
        }
        approximate(undefined);
        const pos = match(path, miles, [coords.longitude, coords.latitude]);
        pos.stamp = timestamp;
        pos.heading = coords.heading;
        pos.speed = coords.speed;
        issue(pos.off ? "Off route · Checking position…" : "");
        locate(pos);
      },
      (e) => {
        if (!live) return;
        approximate(undefined);
        issue(
          e.code === 1
            ? "Location blocked. Allow access and press Start again."
            : "GPS unavailable. Waiting for a fix.",
        );
        locate(undefined);
        if (e.code === 1) start(false);
      },
      { enableHighAccuracy: true, maximumAge: 3000, timeout: 15000 },
    );
    return () => {
      live = false;
      navigator.geolocation.clearWatch(watch);
    };
  }, [active, path, miles, gpsRetry]);
  useEffect(() => {
    setWeatherError("");
    if (!plan || !route) return;
    let request: AbortController | undefined;
    let disposed = false;
    let previous = route.checkpoints;
    async function check() {
      if (disposed || request) return;
      const controller = new AbortController();
      request = controller;
      const timeout = window.setTimeout(() => controller.abort(), 15000);
      try {
        const pos = current.current.fix;
        const passed =
          pos && !pos.off ? pos.mile : active ? reached.current : 0;
        const cps = route!.checkpoints;
        const found = cps.findIndex((c) => c.mile >= passed);
        const idx = found < 0 ? cps.length - 1 : Math.max(1, found);
        const a = cps[idx - 1],
          b = cps[idx] || a;
        const t = Math.min(
          1,
          Math.max(0, (passed - a.mile) / (b.mile - a.mile || 1)),
        );
        const elapsed = Math.round(
          (Date.parse(a.eta) +
            (Date.parse(b.eta) - Date.parse(a.eta)) * t -
            Date.parse(cps[0].eta)) /
            1000,
        );
        const data = await api<Update>(
          "routes/" +
            plan!.plan_id +
            "/watch/?route=" +
            route!.id +
            (active ? "&active=" + route!.id + "&elapsed=" + elapsed : ""),
          undefined,
          "GET",
          controller.signal,
        );
        if (controller.signal.aborted) return;
        const next = data.routes.find((r) => r.id === route!.id)!.checkpoints;
        const changes = next
          .filter((c, i) => {
            const old = previous[i];
            return (
              c.mile >= passed &&
              (old.risk_level !== c.risk_level ||
                Math.abs(Number(c.wind_mph) - Number(old.wind_mph)) >= 3 ||
                Math.abs(Number(c.rain_in_hr) - Number(old.rain_in_hr)) >=
                  0.03 ||
                Math.abs(Number(c.snow_in_hr) - Number(old.snow_in_hr)) >= 0.1)
            );
          })
          .sort(
            (a, b) =>
              severity.indexOf(b.risk_level) - severity.indexOf(a.risk_level),
          );
        previous = next;
        const event = data.events.find(
          (e) => !seen.current.has(JSON.stringify(e)),
        );
        data.events.forEach((e) => seen.current.add(JSON.stringify(e)));
        if (changes.length) {
          const c = changes[0];
          alertUser(
            "Weather changed · " +
              c.risk_level +
              " risk " +
              distance(c.mile - passed, current.current.metric) +
              " ahead. " +
              c.risk_reasons[0],
          );
        } else if (event)
          alertUser(
            "Updated weather on this corridor · " +
              event.level +
              " risk. Review the forecast.",
          );
        save(data);
        setWeatherError(
          next.some((c) => c.mile >= passed && c.risk_level === "Unknown")
            ? "Forecast incomplete ahead. Retrying automatically."
            : "",
        );
      } catch (error) {
        if (!disposed)
          setWeatherError(
            error instanceof Error && error.message.includes("expired")
              ? "Trip expired. Compare routes again."
              : "Weather check delayed. Showing last results and retrying automatically.",
          );
      } finally {
        window.clearTimeout(timeout);
        request = undefined;
      }
    }
    const resume = () => {
      if (!document.hidden) void check();
    };
    void check();
    const timer = window.setInterval(check, 10000);
    document.addEventListener("visibilitychange", resume);
    window.addEventListener("online", resume);
    return () => {
      disposed = true;
      request?.abort();
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", resume);
      window.removeEventListener("online", resume);
    };
  }, [identity, active]);
  const fresh = update?.routes.find((r) => r.id === route?.id);
  const selected = route && fresh ? { ...route, ...fresh } : route;
  const mile = fix && !fix.off ? fix.mile : active ? reached.current : 0;
  const upcoming =
    selected?.directions.filter((d) => miles[d.index] > mile + 0.001) ?? [];
  const next = upcoming[0];
  const remaining = Math.max(0, (miles[miles.length - 1] || 0) - mile);
  const turn = next ? miles[next.index] - mile : remaining;
  const metres = turn * 1609.344;
  const ahead = selected?.checkpoints.find((c) => c.mile > mile);

  // Use only forward checkpoints. The previous matched mile survives a temporary deviation.

  useEffect(() => {
    reached.current = 0;
    joined.current = false;
  }, [identity, active]);
  useEffect(() => {
    if (fix && !fix.off) {
      reached.current = fix.mile;
      joined.current = true;
    }
  }, [fix]);
  const danger = (selected?.checkpoints || []).flatMap((c, i) =>
    (c.risk_level === "Severe" || c.risk_level === "No Travel") &&
    c.mile >= (fix?.off ? reached.current : mile)
      ? [i]
      : [],
  );
  const reason =
    active && fix
      ? danger.length
        ? "weather"
        : fix.off
          ? "deviation"
          : ""
      : "";
  const key = identity + "|" + reason + "|" + danger.join(",");
  useEffect(() => {
    if (!reason || !plan || !route) {
      offSince.current = 0;
      block("");
      cancelRequest();
      return;
    }
    if (!offSince.current) offSince.current = Date.now();
    const delay =
      reason === "weather" || !joined.current
        ? 0
        : Math.max(0, 6000 - (Date.now() - offSince.current));
    const timeout = window.setTimeout(
      async () => {
        const pos = current.current.fix;
        if (!pos || pending.current) return;
        if (!pos.stamp || Date.now() - pos.stamp > 25000) {
          block("Waiting for fresh GPS to reroute.");
          return;
        }
        const controller = new AbortController();
        pending.current = controller;
        busy(true);
        block("");
        priority(
          reason === "weather"
            ? "Severe weather ahead. Looking for a detour."
            : "Off route. Recalculating from your location.",
        );
        try {
          const result = await api<TripPlan>(
            "routes/" + plan.plan_id + "/reroute/",
            {
              origin: deviceOrigin(pos.coord),
              route: route.id,
              hazards: danger,
              interval_miles: interval,
            },
            "POST",
            controller.signal,
          );
          if (controller.signal.aborted) return;
          const candidate = result.routes.find(
            (r) => r.id === result.recommended_route_id,
          );
          if (
            !candidate?.is_eligible ||
            !candidate.checkpoints.length ||
            candidate.checkpoints.some(
              (c) => !["Low", "Moderate", "High"].includes(c.risk_level),
            )
          )
            throw Error("No suitable route. Guidance paused.");
          const latest = current.current.fix;
          if (!latest || Date.now() - (latest.stamp || 0) > 30000)
            throw Error("Waiting for fresh GPS. Guidance paused.");
          const line = candidate.geometry.coordinates;
          const snapped = match(line, lengths(line), latest.coord);
          if (snapped.off)
            throw Error("Position changed while routing. Checking again.");
          adopted.current = result.plan_id + ":" + candidate.id;
          save(undefined);
          locate({ ...snapped, stamp: latest.stamp });
          issue("");
          block("");
          cooldown.current = Date.now() + 15000;
          replace(result, pos.coord);
          priority(
            (reason === "weather"
              ? "Weather detour selected. "
              : "Route updated. ") +
              distance(candidate.distance_miles, current.current.metric) +
              " remaining.",
          );
        } catch (e) {
          if (controller.signal.aborted) return;
          const text =
            (e as Error).message || "Rerouting failed. Guidance paused.";
          block(text);
          priority(text);
          cooldown.current = Date.now() + 60000;
        } finally {
          if (pending.current === controller) {
            pending.current = null;
            busy(false);
            tick((n) => n + 1);
          }
        }
      },
      Math.max(delay, cooldown.current - Date.now()),
    );
    return () => {
      clearTimeout(timeout);
      pending.current?.abort();
      pending.current = null;
      busy(false);
    };
  }, [key, active, retry, !!fix?.stamp && Date.now() - fix.stamp < 25000]);
  const paused = !!reason || rerouting || !!blocked;
  const etaSeconds = useMemo(() => {
    if (!selected || !fix || fix.off) return null;
    const list = selected.checkpoints;
    const i = list.findIndex((c) => c.mile > fix.mile);
    if (i <= 0) return 0;
    const a = list[i - 1],
      b = list[i];
    const projected =
      Date.parse(a.eta) +
      ((Date.parse(b.eta) - Date.parse(a.eta)) * (fix.mile - a.mile)) /
        (b.mile - a.mile);
    return Math.max(0, (Date.parse(selected.arrival_at) - projected) / 1000);
  }, [selected, fix]);
  const hazard = useRef("");
  useEffect(() => {
    if (!active || !fix || fix.off || problem || paused || !ahead) return;
    const gap = ahead.mile - mile;
    const key = identity + ":" + ahead.mile + ":" + ahead.risk_level;
    if (
      gap <= 5 &&
      severity.indexOf(ahead.risk_level) >= 2 &&
      hazard.current !== key
    ) {
      hazard.current = key;
      alertUser(
        ahead.risk_level +
          " weather risk in " +
          distance(gap, metric) +
          ". " +
          ahead.risk_reasons[0],
      );
    }
  }, [active, fix, ahead, problem, identity, metric]);
  const command = fix?.off
    ? "Off route"
    : fix && remaining < 0.04
      ? "Destination reached"
      : !fix
        ? "Locating you…"
        : (metres < 30
            ? "Now"
            : metres < 1000
              ? "In " +
                (metric
                  ? Math.round(metres) + " metres"
                  : Math.round(metres * 3.28) + " feet")
              : "In " + distance(turn, metric)) +
          " · " +
          (next?.text || "Continue toward destination");
  useEffect(() => {
    if (!active || !fix || paused) return;
    if (problem) {
      if (voice && spoken.current !== problem) say(problem);
      spoken.current = problem;
      return;
    }
    const key = fix.off
      ? "off"
      : fix && remaining < 0.04
        ? "arrived"
        : (next?.index ?? "continue") +
          ":" +
          (metres < 30
            ? "now"
            : metres < 150
              ? "near"
              : metres < 1000
                ? "soon"
                : "far");
    if (spoken.current !== key) {
      if (voice) say(command);
      spoken.current = key;
    }
    if (remaining < 0.04) {
      message("Destination reached");
      start(false);
      locate(undefined);
    }
  }, [command, fix, active, problem, voice, paused]);
  return {
    active,
    fix,
    begin,
    coarse,
    retryGPS: () => retryGPS((n) => n + 1),
    stop,
    command,
    metres,
    upcoming,
    progress: mile / (miles[miles.length - 1] || 1),
    voice,
    mute,
    enabled,
    allow,
    notice,
    weatherError,
    message,
    problem: rerouting
      ? "Recalculating route…"
      : blocked ||
        problem ||
        (reason === "weather" ? "Checking severe weather…" : ""),
    rerouting,
    blocked,
    retry: () => {
      cooldown.current = 0;
      tick((n) => n + 1);
    },
    etaSeconds,
    remaining,
    ahead,
    selected,
    update,
  };
}
