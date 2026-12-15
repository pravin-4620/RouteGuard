import { deviceOrigin, locateDevice } from "./lib/location";
import timezoneAt from "@photostructure/tz-lookup";
import { useMemo, useState, useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { Temporal } from "@js-temporal/polyfill";
import {
  X,
  Pencil,
  Trash2,
  ChevronDown,
  ChevronUp,
  Route as Icon,
} from "lucide-react";
import { useGuidance } from "./hooks/useGuidance";
import Driving from "./components/Driving";
import Header from "./components/Header";
import TripPanel, { initial, future } from "./components/TripPanel";
import Results from "./components/RouteComparison";
import { lazy, Suspense } from "react";
const RouteMap = lazy(() => import("./components/RouteMap"));
import Forecast from "./components/ForecastSlider";
import Details from "./components/CheckpointDetails";
import {
  api,
  duration,
  distance,
  type TripPlan,
  type Trip,
  type User,
  type Saved,
  type Checkpoint,
  type Frames,
} from "./api/client";

const emptyPoints: Frames["hourly_data"][number]["points"] = [];
const getPage = () =>
  ["trips", "settings", "save"].includes(location.pathname.slice(1))
    ? location.pathname.slice(1)
    : "";
function App({ user, signOut }: { user: User; signOut: () => Promise<void> }) {
  const [page, show] = useState(getPage),
    [draft, update] = useState(initial),
    [input, remember] = useState<Trip>(),
    [plan, display] = useState<TripPlan | null>(null);
  const [id, select] = useState(""),
    [cp, inspect] = useState<Checkpoint | null>(null),
    [pin, pick] = useState(-1);
  const [busy, wait] = useState(false),
    [error, warn] = useState(""),
    [expanded, expand] = useState(true);

  const [hour, setHour] = useState(0),
    [visible, toggle] = useState(true),
    [metric, units] = useState(localStorage.units !== "mi");
  const trips = useQuery({
    queryKey: ["trips", user.username],
    queryFn: () => api<Saved[]>("trips/"),
    enabled: !!user.username && page === "trips",
  });
  const forecast = useQuery({
    queryKey: ["forecast", plan?.plan_id],
    queryFn: () => api<Frames>("routes/" + plan!.plan_id + "/forecast/"),
    enabled: !!plan && visible,
    refetchInterval: (query) => {
      const data = query.state.data;
      return !data ||
        data.hourly_data.some((frame) => frame.points.length < data.total)
        ? 30000
        : 300000;
    },
  });
  const route = plan?.routes.find((r) => r.id === id);

  async function useHere() {
    wait(true);
    warn("");
    try {
      const place = await locateDevice();
      update((d) => ({
        ...d,
        zone: place.timezone!,
        stops: [place, d.stops[1]],
        now: true,
      }));
    } catch (e) {
      warn((e as Error).message);
    } finally {
      wait(false);
    }
  }
  const nav = useGuidance(
    plan,
    route,
    metric,
    input?.interval_miles || 25,
    (result, at) => {
      const origin = deviceOrigin(at);
      const start = result.routes[0].checkpoints[0].eta;
      display(result);
      select(result.recommended_route_id!);

      remember(
        (old) =>
          old && {
            ...old,
            origin,
            departure_at: start,
            departure_timezone: origin.timezone!,
          },
      );
      update((d) => ({
        ...d,
        stops: [origin, d.stops[1]],
        zone: origin.timezone!,
        now: true,
      }));
      setHour(0);
      arrivalMode(true);
      inspect(null);
    },
  );
  const [eta, arrivalMode] = useState(true);
  const selected = nav.selected;
  const frame = forecast.data?.hourly_data[hour]?.points || emptyPoints;
  const shown = useMemo(() => {
    if (eta || !visible || nav.active || !forecast.data)
      return selected?.checkpoints || [];
    const samples = new Map(frame.map((p) => [p.lat + "," + p.lon, p]));
    function preview(c: Checkpoint): Checkpoint {
      if (eta || !visible || nav.active || !forecast.data) return c;
      const point = samples.get(+c.lat.toFixed(3) + "," + +c.lon.toFixed(3));
      return {
        ...c,
        ...(point || {
          wind_mph: null,
          rain_in_hr: null,
          snow_in_hr: null,
          risk_level: "Unknown" as const,
        }),
        eta: new Date(
          Date.parse(forecast.data.reference_time) + hour * 3600000,
        ).toISOString(),
        risk_reasons: [
          "Forecast preview at +" +
            hour +
            "h. Arrival risk: " +
            c.risk_level +
            ".",
        ],
      };
    }
    return selected?.checkpoints.map(preview) || [];
  }, [
    frame,
    selected?.checkpoints,
    eta,
    visible,
    nav.active,
    forecast.data,
    hour,
  ]);
  const details = cp && shown.find((c) => c.mile === cp.mile);
  const comparison =
    plan && nav.update
      ? {
          ...plan,
          warnings: plan.warnings.filter(
            (w) => !w.startsWith("Weather data unavailable"),
          ),
          ...(!nav.active
            ? {
                recommended_route_id: nav.update.recommended_route_id,
                recommendation_reason: nav.update.recommendation_reason,
              }
            : {}),
          routes: plan.routes.map((r) => ({
            ...r,
            ...nav.update?.routes.find((x) => x.id === r.id),
          })),
        }
      : plan;
  const winner = comparison?.routes.find(
    (r) => r.id === comparison.recommended_route_id,
  );
  const checked = nav.update
    ? "Checked " + new Date(nav.update.checked).toLocaleTimeString()
    : "Checking weather…";
  function begin() {
    arrivalMode(true);
    inspect(null);
    expand(false);
    nav.begin();
  }
  function go(p: string) {
    history.pushState(null, "", "/" + p);
    show(p);
    warn("");
  }
  useEffect(() => {
    const pop = () => show(getPage());
    window.addEventListener("popstate", pop);
    return () => window.removeEventListener("popstate", pop);
  }, []);
  function switchUnits() {
    localStorage.units = metric ? "mi" : "km";
    units(!metric);
  }
  async function run() {
    wait(true);
    warn("");
    try {
      const d = draft;
      const depart = d.now
        ? Temporal.Now.instant()
        : Temporal.PlainDateTime.from(d.date)
            .toZonedDateTime(d.zone, { disambiguation: "reject" })
            .toInstant();
      if (depart.epochMilliseconds < Date.now() - 60000)
        throw Error("Choose a departure in the future.");
      if (depart.epochMilliseconds > Date.now() + 14 * 86400000)
        throw Error("Choose a departure within the next 14 days.");
      const body: Trip = {
        origin: d.stops[0]!,
        destination: d.stops[1]!,
        departure_at: depart.toString(),
        departure_timezone: d.zone,
        load_lb: d.lb,
        interval_miles: d.miles,
      };
      const data = await api<TripPlan>("routes/plan/", body);
      if (!data.routes.length) throw Error("No truck route found.");
      remember(body);
      update(d);
      display(data);
      select(data.recommended_route_id || data.routes[0].id);
      setHour(0);
      arrivalMode(true);
      toggle(true);
      inspect(null);
      expand(window.innerWidth >= 780);
    } catch (e) {
      warn(
        e instanceof RangeError
          ? "Check the local departure date and time."
          : (e as Error).message,
      );
    } finally {
      wait(false);
    }
  }
  function change(id: string) {
    if (nav.active) return;
    select(id);
    inspect(null);
  }
  function edit() {
    nav.stop();
    pick(-1);
    display(null);
    inspect(null);
    expand(true);
    warn("");
  }
  function choosePin(lat: number, lon: number) {
    const stops = [...draft.stops];
    const zone = timezoneAt(lat, lon);
    stops[pin] = {
      lat,
      lon,
      label: lat.toFixed(4) + ", " + lon.toFixed(4),
      timezone: zone,
    };
    update({ ...draft, stops, zone: pin === 0 ? zone : draft.zone });
    pick(-1);
    expand(true);
  }
  async function action(fn: () => Promise<void>) {
    warn("");
    try {
      await fn();
    } catch (e) {
      warn((e as Error).message);
    }
  }
  const message = error && (
    <div className="error" role="alert">
      {error}
    </div>
  );
  return (
    <>
      {!nav.active && (
        <Header
          user={user}
          go={go}
          metric={metric}
          toggle={switchUnits}
          logout={() =>
            action(async () => {
              await signOut();
              go("");
            })
          }
        />
      )}
      <main
        className={nav.active ? "driving" : expanded ? "expanded" : "collapsed"}
      >
        <Suspense fallback={<div className="mapWait">Loading map…</div>}>
          <RouteMap
            metric={metric}
            stops={draft.stops}
            dots={shown}
            coarse={
              nav.active
                ? nav.coarse
                : !plan && draft.stops[0]?.accuracy
                  ? {
                      coord: [draft.stops[0].lon, draft.stops[0].lat],
                      radius: draft.stops[0].accuracy,
                    }
                  : undefined
            }
            fix={nav.fix}
            driving={nav.active}
            progress={nav.progress}
            turnMetres={nav.metres}
            plan={plan}
            id={id}
            select={change}
            inspect={inspect}
            points={visible && !nav.active ? frame : emptyPoints}
            picking={pin !== -1}
            pin={choosePin}
          />
        </Suspense>
        {pin !== -1 ? (
          <button
            className="chip"
            onClick={() => {
              pick(-1);
              expand(true);
            }}
          >
            Tap map to set {pin ? "destination" : "origin"} · Cancel
          </button>
        ) : (
          plan &&
          selected &&
          (nav.active ? (
            <Driving
              nav={nav}
              route={selected}
              metric={metric}
              checked={checked}
            />
          ) : (
            <div className="drivebox">
              <div className="row">
                <strong>
                  {selected.label} · {duration(selected.duration_hours)} ·{" "}
                  {distance(selected.distance_miles, metric)}
                </strong>
                <button
                  className="go"
                  disabled={!selected.is_eligible || !!nav.weatherError}
                  onClick={begin}
                >
                  Start
                </button>
              </div>
              {plan.data_source === "live" && (
                <small>
                  {winner ? (
                    winner.id === id ? (
                      "Recommended"
                    ) : (
                      <button onClick={() => change(winner.id)}>
                        View suggested {winner.label}
                      </button>
                    )
                  ) : (
                    "No recommendation"
                  )}{" "}
                  · {comparison?.recommendation_reason}
                </small>
              )}
              {plan.data_source === "live" && (
                <small>
                  Start uses GPS for guidance and shares your position with
                  routing services when rerouting.
                </small>
              )}
              {plan.data_source === "live" && (
                <div className="row">
                  <button onClick={nav.allow}>
                    {nav.enabled ? "Alerts on · Mute" : "Enable alerts"}
                  </button>
                  <small>{checked} · Every 10s</small>
                </div>
              )}
              {!selected.is_eligible && (
                <small>{selected.eligibility_reason}</small>
              )}
              {nav.problem && <small>{nav.problem}</small>}
              {nav.weatherError && (
                <div role="status" className="notice">
                  {nav.weatherError}
                </div>
              )}
              {nav.notice && (
                <button
                  role="status"
                  className="notice"
                  onClick={() => nav.message("")}
                >
                  {nav.notice} ×
                </button>
              )}
            </div>
          ))
        )}
        <aside key={plan?.plan_id || "form"}>
          <button
            aria-label={plan ? "Route options" : "Plan a trip"}
            className="handle"
            onClick={() => expand(!expanded)}
          >
            {expanded ? "View map" : plan ? "Route options" : "Plan a trip"}
            {expanded ? <ChevronDown /> : <ChevronUp />}
          </button>
          {plan ? (
            <Results
              plan={comparison!}
              id={id}
              dots={shown}
              select={change}
              metric={metric}
              edit={edit}
              save={() => {
                go("save");
              }}
              inspect={(c) => {
                inspect(c);
                if (innerWidth < 780) expand(false);
              }}
            />
          ) : (
            <TripPanel
              locate={useHere}
              draft={draft}
              update={update}
              metric={metric}
              busy={busy}
              run={run}
              pin={(i) => {
                pick(i);
                expand(false);
              }}
            />
          )}
          {!page && message}
          <footer>
            © OpenStreetMap · GeoNames · Open-Meteo
            <br />
            Planning prototype · Verify road restrictions
          </footer>
        </aside>
        {plan && input && !nav.active && (
          <Forecast
            data={forecast.data}
            zone={input.departure_timezone}
            hour={hour}
            points={shown}
            metric={metric}
            eta={eta}
            reset={() => arrivalMode(true)}
            set={(h) => {
              setHour(h);
              arrivalMode(false);
            }}
            visible={visible}
            toggle={() => toggle(!visible)}
            error={forecast.isError}
          />
        )}
        {details && (
          <Details c={details} metric={metric} close={() => inspect(null)} />
        )}
      </main>
      {page && (
        <div
          className="backdrop"
          onKeyDown={(e) => {
            if (e.key === "Escape") go("");
          }}
        >
          <section role="dialog" aria-modal="true" className="modal">
            <div className="row">
              <Icon />
              <button aria-label="Close" onClick={() => go("")}>
                <X />
              </button>
            </div>
            {page === "settings" ? (
              <>
                <h1>Settings</h1>
                <p>Signed in as {user.username}</p>
                <button className="pill" onClick={switchUnits}>
                  Units on this device · {metric ? "Metric" : "Imperial"} ⇄
                </button>
              </>
            ) : page === "save" && plan && input ? (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  const name = new FormData(e.currentTarget).get("name");
                  action(async () => {
                    await api("trips/", { name, inputs: input });
                    await trips.refetch();
                    go("trips");
                  });
                }}
              >
                <h1>Save trip</h1>
                <input
                  aria-label="Trip name"
                  name="name"
                  required
                  maxLength={150}
                  defaultValue={
                    input.origin.label + " → " + input.destination.label
                  }
                />
                <button className="primary">Save</button>
              </form>
            ) : (
              <>
                <h1>My trips</h1>
                {trips.isLoading
                  ? "Loading…"
                  : trips.isError
                    ? "Could not load trips"
                    : !trips.data?.length
                      ? "No saved trips yet."
                      : trips.data.map((t) => (
                          <div className="saved" key={t.id}>
                            <button
                              onClick={() => {
                                const i = t.inputs;
                                update({
                                  stops: [i.origin, i.destination],
                                  zone: i.departure_timezone,
                                  date: future(i.departure_timezone),
                                  lb: i.load_lb,
                                  miles: i.interval_miles,
                                });
                                edit();
                                go("");
                              }}
                            >
                              {t.name}
                            </button>
                            <button
                              aria-label="Rename"
                              onClick={() => {
                                const name = prompt("New name", t.name);
                                if (name)
                                  action(async () => {
                                    await api(
                                      "trips/" + t.id + "/",
                                      { name },
                                      "PATCH",
                                    );
                                    await trips.refetch();
                                  });
                              }}
                            >
                              <Pencil />
                            </button>
                            <button
                              aria-label="Delete"
                              onClick={() => {
                                if (confirm("Delete this trip?"))
                                  action(async () => {
                                    await api(
                                      "trips/" + t.id + "/",
                                      undefined,
                                      "DELETE",
                                    );
                                    await trips.refetch();
                                  });
                              }}
                            >
                              <Trash2 />
                            </button>
                          </div>
                        ))}
                <small>
                  Open a trip to refresh the departure and compare live routes.
                </small>
              </>
            )}
            {message}
          </section>
        </div>
      )}
    </>
  );
}
export default App;
