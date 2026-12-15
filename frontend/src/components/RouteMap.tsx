import { useEffect, useRef, useState } from "react";
import maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { Scan, Layers3, LocateFixed, Compass } from "lucide-react";
import {
  colors,
  type TripPlan,
  type Checkpoint,
  type Point,
  type Location,
} from "../api/client";

// Keep low-risk samples translucent even when adjacent roads share a corridor.
function tint(p: Point) {
  const fraction = Math.min(
    1,
    Math.max(
      (p.wind_mph ?? 0) / 25,
      (p.rain_in_hr ?? 0) / 0.1,
      (p.snow_in_hr ?? 0) / 0.5,
    ),
  );
  const alpha =
    p.risk_level === "Low"
      ? 0.12 + 0.21 * fraction
      : p.risk_level === "Moderate"
        ? 0.46
        : 0.83;
  return (
    colors[p.risk_level] +
    Math.round(alpha * 255)
      .toString(16)
      .padStart(2, "0")
  );
}
type Props = {
  metric: boolean;
  dots: Checkpoint[];
  coarse?: { coord: [number, number]; radius: number };
  progress: number;
  turnMetres: number;
  fix?: {
    snapped?: [number, number];
    speed?: number | null;
    heading?: number | null;
    index: number;
    coord: [number, number];
    off: boolean;
  };
  driving: boolean;
  stops: (Location | null)[];
  plan: TripPlan | null;
  id: string;
  select: (id: string) => void;
  inspect: (c: Checkpoint) => void;
  points: Point[];
  pin: (lat: number, lon: number) => void;
  picking: boolean;
};
const fit = (m: maplibregl.Map, p: TripPlan) => {
  const bounds = new maplibregl.LngLatBounds();
  p.routes.forEach((r) =>
    r.geometry.coordinates.forEach((c) => bounds.extend(c)),
  );
  const phone = m.getContainer().clientWidth < 780;
  m.fitBounds(bounds, {
    padding: phone
      ? { top: 96, bottom: 288, left: 44, right: 44 }
      : {
          top: 164,
          bottom: 233,
          left: Math.min(455, m.getContainer().clientWidth * 0.47),
          right: 86,
        },
    maxZoom: 13,
    duration: 0,
  });
};
export default function RouteMap(props: Props) {
  const [size, resized] = useState(0);
  const [follow, track] = useState(true),
    [north, orient] = useState(false);
  const div = useRef<HTMLDivElement>(null),
    current = useRef(props);
  current.current = props;
  const [m, ready] = useState<maplibregl.Map | null>(null),
    [style, set] = useState("positron"),
    [satellite, sat] = useState(false),
    [satError, report] = useState(false),
    [failed, fail] = useState(false);
  const { plan, id, points, stops, dots, fix, driving } = props;
  useEffect(() => {
    const map = new maplibregl.Map({
      container: div.current!,
      style: "https://tiles.openfreemap.org/styles/" + style,
      center: [12, 23],
      zoom: 1.7,
      attributionControl: { compact: true },
    });
    map.on("dragstart", () => {
      if (current.current.driving) track(false);
    });
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }));
    const observer = new ResizeObserver(() => {
      map.resize();
      if (current.current.driving) resized((n) => n + 1);
      else if (current.current.plan && map.getSource("roads"))
        fit(map, current.current.plan);
    });
    observer.observe(div.current!);
    const timer = setTimeout(() => fail(true), 12000);
    map.on("load", () => {
      clearTimeout(timer);
      fail(false);
      for (const name of [
        "roads",
        "checkpoints",
        "weather",
        "weatherB",
        "accuracy",
      ])
        map.addSource(name, {
          type: "geojson",
          lineMetrics: name === "roads",
          data: { type: "FeatureCollection", features: [] },
        });

      map.addSource("satellite", {
        type: "raster",
        tiles: [
          "https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2024_3857/default/g/{z}/{y}/{x}.jpg",
        ],
        tileSize: 256,
        maxzoom: 14,
        attribution:
          '<a href="https://maps.eox.at/">Sentinel-2 cloudless 2024 by EOX</a> · Copernicus Sentinel data 2024',
      });
      map.addLayer({
        id: "satellite",
        type: "raster",
        source: "satellite",
        layout: { visibility: "none" },
      });
      map.on("error", (e) => {
        if ("sourceId" in e && e.sourceId === "satellite") report(true);
      });
      // Blend between two time slices without treating sample density as risk.
      for (const source of ["weather", "weatherB"]) {
        map.addLayer({
          id: source + "Tint",
          type: "circle",
          source,
          layout: { "circle-sort-key": ["get", "severity"] },
          paint: {
            "circle-color": ["get", "color"],
            "circle-radius": [
              "interpolate",
              ["linear"],
              ["zoom"],
              3,
              10,
              7,
              29,
              10,
              54,
              14,
              105,
            ],
            "circle-blur": 0.79,
            "circle-opacity": 0,
          },
        });
        map.setPaintProperty(source + "Tint", "circle-opacity-transition", {
          duration: matchMedia("(prefers-reduced-motion: reduce)").matches
            ? 0
            : 210,
          delay: 0,
        });
      }
      map.addLayer({
        id: "radius",
        type: "fill",
        source: "accuracy",
        paint: { "fill-color": "#1479ff", "fill-opacity": 0.16 },
      });
      map.addLayer({
        id: "radiusLine",
        type: "line",
        source: "accuracy",
        paint: {
          "line-color": "#1479ff",
          "line-width": 2,
          "line-dasharray": [3, 3],
        },
      });
      for (const active of [false, true])
        for (const casing of [true, false]) {
          const layer =
            (active ? "active" : "alt") + (casing ? "border" : "line");
          map.addLayer({
            id: layer,
            type: "line",
            source: "roads",
            filter: ["==", "active", active],
            layout: { "line-join": "round", "line-cap": "round" },
            paint: {
              "line-color": casing ? "#fff" : active ? "#006866" : "#8574d6",
              "line-width": (active ? 6 : 4) + (casing ? 4 : 0),
            },
          });
        }
      map.addLayer({
        id: "dots",
        type: "circle",
        source: "checkpoints",
        paint: {
          "circle-radius": 7,
          "circle-color": ["get", "color"],
          "circle-stroke-color": "white",
          "circle-stroke-width": 2,
        },
      });
      map.on("click", (e) => {
        const p = current.current;
        if (p.picking) {
          p.pin(e.lngLat.lat, e.lngLat.wrap().lng);
          return;
        }
        if (p.driving) return;
        const f = map.queryRenderedFeatures(e.point, {
          layers: ["dots", "activeline", "altline"],
        })[0];
        if (!f || !p.plan) return;
        const route = p.plan.routes.find((r) => r.id === f.properties.id);
        if (!route) return;
        p.select(route.id);
        if (f.layer.id === "dots")
          p.inspect(route.checkpoints[f.properties.index]);
      });
      ready(map);
    });
    return () => {
      clearTimeout(timer);
      observer.disconnect();
      ready(null);
      map.remove();
    };
  }, [style]);
  useEffect(() => {
    if (!m || !m.getSource("roads")) return;
    if (!plan) {
      const pins: maplibregl.Marker[] = [];
      const bounds = new maplibregl.LngLatBounds();
      stops.forEach((p, i) => {
        if (!p) return;
        const el = document.createElement("div");
        el.className = "placemark";
        const badge = document.createElement("b");
        badge.textContent = i ? "B" : "A";
        el.append(badge, document.createTextNode(p.label.split(",")[0]));
        const c: [number, number] = [p.lon, p.lat];
        pins.push(
          new maplibregl.Marker({ element: el, anchor: "bottom" })
            .setLngLat(c)
            .addTo(m),
        );
        bounds.extend(c);
      });
      const small = innerWidth < 780;
      if (pins.length === 2)
        m.fitBounds(bounds, {
          maxZoom: 12,
          padding: small
            ? { left: 65, right: 110, top: 85, bottom: innerHeight * 0.74 }
            : {
                left: Math.min(490, innerWidth * 0.52),
                right: 130,
                top: 115,
                bottom: 115,
              },
          duration: 0,
        });
      return () => pins.forEach((x) => x.remove());
    }
    if (!driving) fit(m, plan);
    const coords = (plan.routes.find((r) => r.id === id) ?? plan.routes[0])
      .geometry.coordinates;
    const markers = [coords[0], coords[coords.length - 1]].map((c, i) => {
      const el = document.createElement("div");
      el.className = "marker";
      el.textContent = i ? "B" : "A";
      if (driving && !i) el.hidden = true;
      return new maplibregl.Marker({ element: el }).setLngLat(c).addTo(m);
    });

    return () => {
      markers.forEach((x) => x.remove());
    };
  }, [m, plan, stops, driving, id]);
  useEffect(() => {
    if (!m?.getSource("roads")) return;
    m.getSource<maplibregl.GeoJSONSource>("roads")!.setData({
      type: "FeatureCollection",
      features: (plan?.routes || [])
        .filter((r) => !driving || r.id === id)
        .map((r) => ({
          type: "Feature",
          geometry: r.geometry,
          properties: { id: r.id, active: r.id === id },
        })),
    });
  }, [m, plan, id, driving]);
  useEffect(() => {
    if (!m?.getSource("checkpoints")) return;
    m.getSource<maplibregl.GeoJSONSource>("checkpoints")!.setData({
      type: "FeatureCollection",
      features: dots.map((c, index) => ({
        type: "Feature",
        properties: { index, id, color: colors[c.risk_level] },
        geometry: { type: "Point", coordinates: [c.lon, c.lat] },
      })),
    });
  }, [m, id, plan, dots]);
  const channel = useRef(0);
  useEffect(() => {
    if (!m?.getLayer("weatherTint")) return;
    const timer = window.setTimeout(
      () => {
        const sources = ["weather", "weatherB"];
        const next = sources[channel.current ^ 1];
        m.getSource<maplibregl.GeoJSONSource>(next)!.setData({
          type: "FeatureCollection",
          features: points.map((p) => ({
            type: "Feature",
            geometry: { type: "Point", coordinates: [p.lon, p.lat] },
            properties: {
              color: tint(p),
              severity: Object.keys(colors).indexOf(p.risk_level),
            },
          })),
        });
        m.setPaintProperty(
          sources[channel.current] + "Tint",
          "circle-opacity",
          0,
        );
        m.setPaintProperty(
          next + "Tint",
          "circle-opacity",
          points.length ? 0.78 : 0,
        );
        channel.current ^= 1;
      },
      points.length ? 55 : 0,
    );
    return () => clearTimeout(timer);
  }, [points, m]);
  const coarse = props.coarse;
  useEffect(() => {
    const source = m?.getSource<maplibregl.GeoJSONSource>("accuracy");
    if (!source || !m) return;
    if (!coarse) {
      source.setData({ type: "FeatureCollection", features: [] });
      return;
    }
    const [x, y] = coarse.coord;
    const dy = coarse.radius / 111195,
      dx = dy / Math.max(0.01, Math.cos((y * Math.PI) / 180));
    const ring = Array.from({ length: 64 }, (_, i) => [
      x + dx * Math.cos((i * Math.PI) / 32),
      y + dy * Math.sin((i * Math.PI) / 32),
    ]);
    ring.push(ring[0]);
    source.setData({ type: "Polygon", coordinates: [ring] });
    if (!driving || follow) {
      m.setPitch(0);
      m.setBearing(0);
      m.fitBounds(
        [
          [x - dx, y - dy],
          [x + dx, y + dy],
        ],
        {
          bearing: 0,
          pitch: 0,
          padding: {
            top: driving && innerHeight > 540 ? 175 : 64,
            bottom: driving && innerHeight > 540 ? 165 : 60,
            left: !driving && innerWidth > 780 ? 411 : 46,
            right: 74,
          },
          maxZoom: 16,
          duration: 420,
        },
      );
    }
  }, [
    m,
    coarse?.radius,
    coarse?.coord[0],
    coarse?.coord[1],
    driving,
    follow,
    stops,
  ]);
  useEffect(() => {
    if (!m || driving || !dots.length || !m.getSource("roads")) return;
    const tags: maplibregl.Marker[] = [];
    const indexes = innerWidth < 780 ? [0.5] : [0.25, 0.5, 0.75];
    const used = new Set<number>();
    for (const f of indexes) {
      const index = Math.round(f * (dots.length - 1));
      if (index === 0 || index === dots.length - 1 || used.has(index)) continue;
      used.add(index);
      const c = dots[index];
      const tag = document.createElement("button");
      tag.className = "weatherLabel";
      const wind =
        c.wind_mph === null
          ? ""
          : Math.round(c.wind_mph * (props.metric ? 1.609344 : 1)) +
            (props.metric ? " km/h" : " mph");
      tag.textContent = c.risk_level + (wind ? " · " + wind : "");
      tag.style.borderColor = colors[c.risk_level];
      tag.setAttribute(
        "aria-label",
        "Checkpoint " + index + " " + tag.textContent + " wind",
      );
      tag.onclick = (e) => {
        e.stopPropagation();
        current.current.inspect(c);
      };
      tags.push(
        new maplibregl.Marker({
          element: tag,
          anchor: f === 0.5 ? "top" : "bottom",
          offset: [0, f === 0.5 ? 12 : -12],
        })
          .setLngLat([c.lon, c.lat])
          .addTo(m),
      );
    }
    return () => tags.forEach((t) => t.remove());
  }, [dots, driving, m, props.metric]);
  useEffect(() => {
    if (!m?.getLayer("satellite")) return;
    m.setLayoutProperty(
      "satellite",
      "visibility",
      satellite ? "visible" : "none",
    );
  }, [m, satellite]);
  const located = useRef(false);
  const marker = useRef<maplibregl.Marker | null>(null);
  const path = plan?.routes.find((r) => r.id === id)?.geometry.coordinates;
  useEffect(() => {
    if (!m?.getLayer("activeline")) return;
    m.setPaintProperty("activeline", "line-width", driving ? 9 : 6);
    m.setPaintProperty("activeborder", "line-width", driving ? 13 : 10);
    m.setPaintProperty(
      "activeline",
      "line-gradient",
      driving
        ? [
            "step",
            ["line-progress"],
            "#87999f",
            Math.max(0, Math.min(1, props.progress)),
            "#126aff",
          ]
        : null,
    );
  }, [m, driving, props.progress]);
  useEffect(() => {
    if (!m || !driving || !path) return;
    const el = document.createElement("div");
    el.className = "gps";
    el.setAttribute("aria-label", "Current position");
    const cursor = new maplibregl.Marker({
      element: el,
      rotationAlignment: "map",
      pitchAlignment: "viewport",
    }).setLngLat(path[0]);
    located.current = false;
    marker.current = cursor;
    return () => {
      cursor.remove();
      marker.current = null;
    };
  }, [m, driving, path]);
  useEffect(() => {
    if (!m || !driving || !path || !marker.current) return;
    const pos = fix?.snapped ?? fix?.coord ?? path[0];
    let ahead = fix?.index ?? 0;
    const lngScale = Math.cos((pos[1] * Math.PI) / 180);
    while (
      ahead < path.length - 1 &&
      (ahead === (fix?.index ?? 0) ||
        Math.hypot(
          (path[ahead][0] - pos[0]) * lngScale,
          path[ahead][1] - pos[1],
        ) *
          111195 <
          22)
    )
      ahead++;
    const roadBearing =
      (Math.atan2(
        (path[ahead][0] - pos[0]) * lngScale,
        path[ahead][1] - pos[1],
      ) *
        180) /
      Math.PI;
    const heading =
      fix?.heading != null &&
      Number.isFinite(fix.heading) &&
      (fix.speed ?? 0) > 2
        ? fix.heading
        : fix?.off
          ? 0
          : roadBearing;
    const cursor = marker.current;
    if (fix) {
      located.current = true;
      cursor.setLngLat(pos).setRotation(heading);
      if (!cursor.getElement().isConnected) cursor.addTo(m);
    } else cursor.remove();
    if (!follow || (!fix && (located.current || current.current.coarse)))
      return;
    const width = m.getContainer().clientWidth,
      height = m.getContainer().clientHeight;
    const zoom =
      props.turnMetres < 250
        ? 17
        : props.turnMetres < 950
          ? 16.3
          : (fix?.speed ?? 0) > 18
            ? 14.7
            : 15.6;
    m.easeTo({
      center: pos,
      offset: [
        width >= 780 || (height < 510 && width > height)
          ? Math.min(190, width * 0.19)
          : 0,
        height * 0.105,
      ],
      bearing: north ? 0 : heading,
      zoom,
      pitch: north ? 0 : 49,
      duration: Math.abs(m.getZoom() - zoom) > 3 ? 700 : 520,
    });
  }, [m, path, driving, fix, north, follow, props.turnMetres, size]);
  useEffect(() => {
    track(true);
  }, [driving, plan]);
  useEffect(() => {
    if (!driving && m?.getSource("roads") && plan) {
      m.setPitch(0);
      m.setBearing(0);
      fit(m, plan);
    }
  }, [driving, m, plan]);
  return (
    <>
      <div className={"map " + (props.picking ? "pick" : "")} ref={div} />
      <div className="tools">
        <button
          aria-label={driving && !follow ? "Recenter" : "Fit route"}
          title={driving && !follow ? "Recenter" : "Overview"}
          onClick={() => {
            if (driving && !follow) {
              track(true);
              return;
            }
            if (driving) track(false);
            if (m && plan) {
              m.setPitch(0);
              m.setBearing(0);
              if (driving && path) {
                const bounds = new maplibregl.LngLatBounds();
                path.forEach((c) => bounds.extend(c));
                if (fix) bounds.extend(fix.coord);
                const tall = innerHeight > 520;
                m.fitBounds(bounds, {
                  duration: 450,
                  maxZoom: 15,
                  padding: {
                    left:
                      innerWidth >= 780 || !tall
                        ? Math.min(innerWidth * 0.46, 460)
                        : 32,
                    right: 76,
                    top: tall ? 185 : 36,
                    bottom: tall ? 172 : 36,
                  },
                });
              } else fit(m, plan);
            } else m?.flyTo({ zoom: 2 });
          }}
        >
          {driving && !follow ? <LocateFixed /> : <Scan />}
        </button>
        {driving && (
          <button
            aria-pressed={north}
            title={north ? "Heading up" : "North up"}
            aria-label={north ? "Heading up" : "North up"}
            onClick={() => {
              track(true);
              orient(!north);
            }}
          >
            <Compass />
          </button>
        )}
        <button
          aria-label="Satellite"
          title="Satellite"
          aria-pressed={satellite}
          onClick={() => {
            report(false);
            sat(!satellite);
          }}
        >
          <Layers3 />
          <span>{satellite ? "Street" : "Satellite"}</span>
        </button>
      </div>
      {satError && satellite && (
        <button className="maperror" onClick={() => sat(false)}>
          Satellite unavailable · Street map
        </button>
      )}
      {failed && (
        <button
          className="maperror"
          onClick={() => set(style === "positron" ? "liberty" : "positron")}
        >
          Map unavailable · Try another style
        </button>
      )}
    </>
  );
}
