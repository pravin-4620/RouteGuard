import { useState, useEffect } from "react";
import {
  LocateFixed,
  ArrowDownUp,
  ArrowRight,
  MapPin,
  Globe2,
  Package,
  MapPinned,
} from "lucide-react";
import {
  api,
  distance,
  type Location,
  type LocationSearchResult,
} from "../api/client";
import { Temporal } from "@js-temporal/polyfill";

export const future = (zone: string) =>
  Temporal.Now.zonedDateTimeISO(zone)
    .add({ hours: 1 })
    .toPlainDateTime()
    .toString({ smallestUnit: "minute" });
export type Draft = {
  stops: (Location | null)[];
  zone: string;
  date: string;
  now?: boolean;
  lb: number;
  miles: number;
};
export const initial = (): Draft => ({
  stops: [null, null],
  zone: Temporal.Now.timeZoneId(),
  date: future(Temporal.Now.timeZoneId()),
  lb: 15000 / 0.45359237,
  miles: 25,
});

function Search({
  place,
  index,
  change,
  pin,
}: {
  place: Location | null;
  index: number;
  change: (l: Location | null) => void;
  pin: () => void;
}) {
  const [text, setText] = useState(place?.label || ""),
    [open, show] = useState(false),
    [list, setList] = useState<Location[]>([]),
    [active, set] = useState(0),
    [status, message] = useState("");
  useEffect(() => {
    if (place) setText(place.label);
  }, [place]);
  useEffect(() => {
    if (!open || text.trim().length < 2) return;
    const ctrl = new AbortController();
    setList([]);
    message("Searching…");
    set(0);
    const timer = setTimeout(
      () =>
        api<LocationSearchResult>(
          "locations/?q=" + encodeURIComponent(text),
          undefined,
          "GET",
          ctrl.signal,
        )
          .then((d) => {
            setList(d.candidates);
            message("No match. Try a nearby city or drop a pin.");
          })
          .catch(() => {
            if (!ctrl.signal.aborted)
              message("Search unavailable. Drop a pin instead.");
          }),
      300,
    );
    return () => {
      clearTimeout(timer);
      ctrl.abort();
    };
  }, [text, open]);
  const choose = (l: Location) => {
    change(l);
    setText(l.label);
    show(false);
  };
  return (
    <div className="field search">
      <i className={index ? "end" : "start"} />
      <label>
        {index ? "Destination" : "Origin"}
        <input
          placeholder="Search a city"
          value={text}
          onFocus={(e) => {
            e.target.select();
            if (!place) show(true);
          }}
          onBlur={() => show(false)}
          onChange={(e) => {
            setText(e.target.value);
            change(null);
            show(true);
          }}
          onKeyDown={(e) => {
            if (e.key === "Escape") show(false);
            if (e.key === "ArrowDown")
              set(Math.min(active + 1, list.length - 1));
            if (e.key === "ArrowUp") set(Math.max(0, active - 1));
            if (e.key === "Enter" && open) {
              e.preventDefault();
              if (list[active]) choose(list[active]);
            }
          }}
        />
      </label>
      <button
        type="button"
        aria-label={"Pin " + (index ? "destination" : "origin")}
        onClick={pin}
      >
        <MapPin />
      </button>
      {open && text.length > 1 && (
        <div className="suggest">
          {list.length ? (
            list.map((l, i) => (
              <button
                type="button"
                className={active === i ? "chosen" : ""}
                key={i}
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => choose(l)}
              >
                {l.label}
              </button>
            ))
          ) : (
            <small>{status}</small>
          )}
        </div>
      )}
    </div>
  );
}

export default function TripPanel({
  draft,
  locate,
  update,
  metric,
  run,
  busy,
  pin,
}: {
  locate: () => void;
  draft: Draft;
  update: (d: Draft) => void;
  metric: boolean;
  run: () => void;
  busy: boolean;
  pin: (i: number) => void;
}) {
  const { stops, zone, date, lb, miles } = draft;
  const [version, reset] = useState(0);
  const change = (i: number, l: Location | null) => {
    const pair = [...stops];
    pair[i] = l;
    update({
      ...draft,
      stops: pair,
      zone: i === 0 && l?.timezone ? l.timezone : zone,
      date:
        i === 0 && l?.timezone && draft.date === future(zone)
          ? future(l.timezone)
          : draft.date,
    });
  };
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        run();
      }}
    >
      <div className="row">
        <h1>Plan a trip</h1>
      </div>
      <div className="origin-tools">
        <button disabled={busy} className="here" type="button" onClick={locate}>
          <LocateFixed />
          Use current location
        </button>
        <label>
          <input
            type="checkbox"
            checked={!!draft.now}
            onChange={(e) =>
              update({
                ...draft,
                now: e.target.checked,
                date: e.target.checked ? date : future(zone),
              })
            }
          />
          Leave now
        </label>
      </div>
      {stops[0]?.accuracy && (
        <div className="gpsHint">
          Location accurate to about{" "}
          {distance(stops[0].accuracy / 1609.344, metric)}. Check the blue
          circle or{" "}
          <button type="button" onClick={() => pin(0)}>
            pin your exact origin
          </button>
          .
        </div>
      )}
      <div className="stops">
        {stops.map((l, i) => (
          <Search
            key={version + "-" + i}
            place={l}
            index={i}
            change={(v) => change(i, v)}
            pin={() => pin(i)}
          />
        ))}
        <button
          type="button"
          className="swap"
          aria-label="Swap locations"
          onClick={() => {
            reset(version + 1);
            update({
              ...draft,
              stops: [...stops].reverse(),
              zone: stops[1]?.timezone || zone,
            });
          }}
        >
          <ArrowDownUp />
        </button>
      </div>
      <div className="row">
        <strong>Departure</strong>
        <span className="zone">
          <Globe2 />
          <select
            aria-label="Departure time zone"
            value={zone}
            onChange={(e) => update({ ...draft, zone: e.target.value })}
          >
            {Array.from(
              new Set([zone, "UTC", ...Intl.supportedValuesOf("timeZone")]),
            ).map((z) => (
              <option key={z}>{z}</option>
            ))}
          </select>
        </span>
      </div>
      {!draft.now ? (
        <div className="dates">
          <input
            type="date"
            aria-label="Departure date"
            required
            value={date.split("T")[0]}
            onChange={(e) =>
              update({
                ...draft,
                date: e.target.value + "T" + date.split("T")[1],
              })
            }
          />
          <input
            aria-label="Departure time"
            type="time"
            required
            value={date.split("T")[1]}
            onChange={(e) =>
              update({
                ...draft,
                date: date.split("T")[0] + "T" + e.target.value,
              })
            }
          />
        </div>
      ) : (
        <p>Leaving when you compare routes</p>
      )}
      <strong>Cargo weight</strong>
      <div className="field cargo">
        <Package />
        <input
          type="number"
          min="0"
          step="any"
          required
          aria-label="Cargo weight"
          value={
            Number.isNaN(lb) ? "" : +(lb * (metric ? 0.45359237 : 1)).toFixed(3)
          }
          onChange={(e) =>
            update({
              ...draft,
              lb: e.target.valueAsNumber / (metric ? 0.45359237 : 1),
            })
          }
        />
        <b>{metric ? "kg" : "lb"}</b>
      </div>
      <strong>Weather checkpoints</strong>
      <div className="choices">
        {[10, 25, 50].map((m) => (
          <button
            type="button"
            key={m}
            aria-pressed={miles === m}
            onClick={() => update({ ...draft, miles: m })}
          >
            {distance(m, metric)}
          </button>
        ))}
      </div>
      <button className="primary" disabled={busy || !stops.every(Boolean)}>
        <MapPinned />
        {busy ? "Checking routes…" : "Compare routes"}
        <ArrowRight />
      </button>
    </form>
  );
}
