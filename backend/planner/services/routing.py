"""Truck road geometry and maneuver times. No implicit synthetic routes."""

import asyncio
import json
import math
from dataclasses import dataclass
from itertools import product

import httpx
import polyline
from django.conf import settings
from django.core.cache import cache

from .checkpoints import Coordinate, haversine_distance
from .geocoding import cities


class DistanceLimit(ValueError):
    """The truck provider cannot handle this distance in one request."""


@dataclass
class Route:
    id: str
    label: str
    distance_miles: float
    duration_seconds: float
    geometry: list
    segment_times: list
    directions: list
    stops: tuple = ()


@dataclass
class RouteResult:
    routes: list
    source: str


def road(points, seconds, steps):
    lengths = [haversine_distance(a, b) for a, b in zip(points, points[1:])]
    total = sum(lengths)
    if not total or not seconds:
        raise ValueError("Empty route")
    times = [d * seconds / total for d in lengths]
    for start, end, duration in steps:
        span = sum(lengths[start:end])
        if span:
            times[start:end] = [duration * d / span for d in lengths[start:end]]
    scale = seconds / sum(times)
    return Route("", "", total, seconds, points, [t * scale for t in times], [])


def decode(shape, seconds, steps, directions=None):
    r = road([Coordinate(*p) for p in polyline.decode(shape, 6)], seconds, steps)
    r.directions = directions or []
    return r


async def valhalla(client, a, b, extra=None):
    payload = dict(locations=[a, b], costing="truck", alternates=2, units="kilometers")
    if extra:
        payload.update(extra)
    if "openstreetmap.de" in settings.VALHALLA_URL:
        for _ in range(16):
            if cache.add("valhalla-limit", 1, 1):
                break
            await asyncio.sleep(0.1)
        else:
            raise ValueError("Routing busy")
    r = await client.get(
        settings.VALHALLA_URL,
        params={"json": json.dumps(payload, separators=(",", ":"))},
        headers={"X-Client-Id": "RouteGuard-local-assessment"},
    )
    if r.status_code == 400:
        if r.json().get("error_code") == 154:
            raise DistanceLimit()
        if r.json().get("error_code") in (170, 171, 442, 443):
            return []
        raise ValueError("Trip exceeds the routing service limits or is unsupported.")
    r.raise_for_status()
    data = r.json()
    routes = []
    for opt in [data, *data.get("alternates", [])]:
        leg = opt["trip"]["legs"][0]
        steps = [
            (m["begin_shape_index"], m["end_shape_index"], m["time"])
            for m in leg["maneuvers"]
        ]
        route = decode(leg["shape"], leg["summary"]["time"], steps)
        route.directions = [
            dict(index=m["begin_shape_index"], text=m["instruction"])
            for m in leg["maneuvers"]
            if m.get("instruction")
        ]
        routes.append(route)
    return routes


async def geoapify(client, a, b):
    async def option(kind):
        waypoints = "|".join(f"{p['lat']},{p['lon']}" for p in (a, b))
        r = await client.get(
            "https://api.geoapify.com/v1/routing",
            params=dict(
                waypoints=waypoints,
                mode="truck",
                type=kind,
                apiKey=settings.GEOAPIFY_API_KEY,
            ),
        )
        r.raise_for_status()
        features = r.json()["features"]
        if not features:
            return None
        feature = features[0]
        prop = feature["properties"]
        coords = feature["geometry"]["coordinates"][0]
        steps = [
            (s["from_index"], s["to_index"], s["time"])
            for s in prop["legs"][0]["steps"]
        ]
        route = road([Coordinate(y, x) for x, y in coords], prop["time"], steps)
        route.directions = [
            dict(index=s["from_index"], text=s["instruction"]["text"])
            for s in prop["legs"][0]["steps"]
            if s.get("instruction", {}).get("text")
        ]
        return route

    results = await asyncio.gather(
        *(option(k) for k in ("balanced", "short", "less_maneuvers")),
        return_exceptions=True,
    )
    if all(isinstance(r, Exception) for r in results):
        raise ValueError("Routing unavailable")
    return [r for r in results if isinstance(r, Route)]


def point_at(route, fraction):
    target = route.distance_miles * fraction
    for a, b in zip(route.geometry, route.geometry[1:]):
        length = haversine_distance(a, b)
        if length and target <= length:
            return Coordinate(
                a.lat + (b.lat - a.lat) * target / length,
                a.lon + (b.lon - a.lon) * target / length,
            )
        target -= length
    return route.geometry[-1]


def footprint(route, size):
    # Equal-distance samples avoid overweighting intersections with many vertices.

    counts = max(250, min(5000, math.ceil(route.distance_miles / (size * 25))))
    cells = set()
    step = route.distance_miles / counts
    progress = next_sample = 0
    for a, b in zip(route.geometry, route.geometry[1:]):
        length = haversine_distance(a, b)
        while length and next_sample < progress + length:
            t = (next_sample - progress) / length
            cells.add(
                (
                    round((a.lat + (b.lat - a.lat) * t) / size),
                    round((a.lon + (b.lon - a.lon) * t) / size),
                )
            )
            next_sample += step
        progress += length
    return cells


def distinct(routes):
    if not routes:
        return []
    unique = []
    grids = []
    size = min(0.01, max(0.00012, routes[0].distance_miles / 18000))
    for route in routes:
        if (
            route.distance_miles > routes[0].distance_miles * 1.5
            or route.duration_seconds > routes[0].duration_seconds * 1.95
        ):
            continue
        grid = footprint(route, size)
        if not grid or any(len(grid & g) / len(grid | g) > 0.91 for g in grids):
            continue
        unique.append(route)
        grids.append(grid)
        if len(unique) == 3:
            break
    return unique


def diversions(routes, a, b):
    # Exclude small central corridors, leaving endpoint access intact.
    for fraction in (0.5,):
        rings = []
        for route in routes:
            p = point_at(route, fraction)
            dy = min(0.005, max(0.0004, route.distance_miles * 0.00016))
            dx = dy / max(0.2, math.cos(math.radians(p.lat)))
            rings.append(
                [
                    [round(p.lon + dx * x, 6), round(p.lat + dy * y, 6)]
                    for x, y in [(-1, -1), (1, -1), (1, 1), (-1, 1), (-1, -1)]
                ]
            )
        yield dict(exclude_polygons=rings)
    yield dict(costing_options={"truck": {"use_highways": 0.25, "use_tolls": 0.05}})
    # A through point requires a continuous road path, not a stop or U-turn.
    mid = point_at(routes[0], 0.5)
    cos = max(0.2, math.cos(math.radians(mid.lat)))
    x = (b["lon"] - a["lon"]) * cos
    y = b["lat"] - a["lat"]
    for sign in (1, -1):
        offset = (
            sign * min(1.0, 0.078 * math.hypot(x, y)) / max(0.00001, math.hypot(x, y))
        )
        yield dict(
            locations=[
                a,
                dict(
                    type="through",
                    lat=round(mid.lat + x * offset, 6),
                    lon=round(mid.lon - y * offset / cos, 6),
                ),
                b,
            ],
            alternates=0,
        )


def intermediate_stops(a, b):
    # Target ~1,100 km legs, leaving room for snapping to nearby towns.
    miles = haversine_distance(Coordinate(**a), Coordinate(**b))
    count = max(2, math.ceil(miles / 685))
    if count > 4:
        raise DistanceLimit()
    delta = (b["lon"] - a["lon"] + 180) % 360 - 180
    for i in range(1, count):
        target = Coordinate(
            a["lat"] + (b["lat"] - a["lat"]) * i / count,
            (a["lon"] + delta * i / count + 180) % 360 - 180,
        )

        def distance(city):
            return haversine_distance(target, Coordinate(city["lat"], city["lon"]))

        city = min((entry[2] for entry in cities()), key=distance)
        if distance(city) > 100:
            raise DistanceLimit()
        yield city


def join_legs(legs, stops):
    points, times, directions = [], [], []
    for i, leg in enumerate(legs):
        if i and haversine_distance(points[-1], leg.geometry[0]) * 1609.344 > 5:
            return None
        offset = len(times)
        points.extend(leg.geometry[1:] if i else leg.geometry)
        times.extend(leg.segment_times)
        for step in leg.directions:
            if i < len(stops) and step["index"] == len(leg.geometry) - 1:
                continue
            directions.append(dict(step, index=offset + step["index"]))
    return Route(
        "",
        "",
        sum(r.distance_miles for r in legs),
        sum(r.duration_seconds for r in legs),
        points,
        times,
        directions,
        tuple(city["label"] for city in stops),
    )


async def long_trip(client, a, b):
    stops = list(intermediate_stops(a, b))
    sections = []
    start = a
    for end in [*stops, b]:
        choices = await valhalla(client, start, dict(lat=end["lat"], lon=end["lon"]))
        if not choices:
            raise DistanceLimit()
        sections.append(choices[:3])
        start = vars(choices[0].geometry[-1])
    options = []
    for legs in sorted(
        product(*sections), key=lambda group: sum(r.duration_seconds for r in group)
    ):
        route = join_legs(legs, stops)
        if route:
            options = distinct([*options, route])
            if len(options) == 3:
                break
    if not options:
        raise DistanceLimit()
    return options


async def find_options(client, a, b, provider):
    try:
        routes = distinct(
            await (geoapify if provider == "geoapify" else valhalla)(client, a, b)
        )
    except DistanceLimit:
        return await long_trip(client, a, b)
    if not routes or len(routes) == 3:
        return routes
    for extra in diversions(routes, a, b):
        try:
            candidates = await valhalla(client, a, b, extra)
        except (ValueError, KeyError, IndexError):
            continue
        except httpx.HTTPError:
            break
        routes = distinct(routes + candidates)
        if len(routes) == 3:
            break
    return routes


async def calculate_routes(origin_lat, origin_lon, dest_lat, dest_lon, recovery=None):
    a, b = dict(lat=origin_lat, lon=origin_lon), dict(lat=dest_lat, lon=dest_lon)
    provider = "geoapify" if settings.GEOAPIFY_API_KEY else "valhalla"
    key = f"options:{provider}:{origin_lat}:{origin_lon}:{dest_lat}:{dest_lon}"
    if recovery is not None:
        async with httpx.AsyncClient(timeout=8) as client:
            routes = await recovery_options(client, a, b, recovery)
    elif (cached := cache.get(key)) is not None:
        return cached
    else:
        async with httpx.AsyncClient(timeout=12) as client:
            routes = await find_options(client, a, b, provider)
    unique = []
    for route in routes:
        letter = "ABC"[len(unique)]
        route.id = "route-" + letter.lower()
        route.label = "Route " + letter
        unique.append(route)
        if len(unique) == 3:
            break
    result = RouteResult(unique, "live")
    if recovery is None:
        cache.set(key, result, 3600)
    return result


def route_to_geojson(route):
    return dict(type="LineString", coordinates=[[p.lon, p.lat] for p in route.geometry])


def clears_hazards(route, hazards):
    """Check the whole polyline, including road segments between weather samples."""
    for lat, lon in hazards:
        scale = math.cos(math.radians(lat))
        prev = None
        for p in route.geometry:
            curr = ((p.lon - lon) * scale, p.lat - lat)
            if prev is not None:
                x, y = prev
                dx, dy = curr[0] - x, curr[1] - y
                t = max(0, min(1, -(x * dx + y * dy) / (dx * dx + dy * dy or 1)))
                if math.hypot(x + t * dx, y + t * dy) * 111195 < 450:
                    return False
            prev = curr
    return True


async def recovery_options(client, a, b, hazards):
    # Use the public truck router only. Keep exclusions within its perimeter budget.
    if not hazards:
        return await find_options(client, a, b, "valhalla")
    rings = []
    for lat, lon in hazards[:2]:
        dx = 0.005 / max(0.2, math.cos(math.radians(lat)))
        rings.append(
            [
                [lon + x * dx, lat + y * 0.005]
                for x, y in [(-1, -1), (1, -1), (1, 1), (-1, 1), (-1, -1)]
            ]
        )
    filtered = []
    for options in [
        dict(exclude_polygons=rings),
        {},
        dict(costing_options={"truck": {"use_highways": 0.2, "use_tolls": 0.1}}),
    ]:
        try:
            choices = await valhalla(client, a, b, options)
        except DistanceLimit:
            choices = await long_trip(client, a, b)
            return [r for r in choices if clears_hazards(r, hazards)]
        except ValueError:
            continue
        filtered.extend(r for r in choices if clears_hazards(r, hazards))
        if len(distinct(filtered)) >= 3:
            break
    return distinct(filtered)
