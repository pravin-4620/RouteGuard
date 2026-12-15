"""Share provider updates by road area. Never share GPS, plan IDs or drivers."""

from dataclasses import asdict
from datetime import datetime, timedelta, timezone

from django.core.cache import cache

from .planning import serialize_checkpoint
from .ranking import calculate_route_risk_miles, rank_routes
from .risk import WeatherData, assess_checkpoint
from .weather import fetch_forecasts_batch, get_weather_at_time


def cells(route):
    return {(round(y * 10), round(x * 10)) for x, y in route.geometry["coordinates"]}


def publish(cp, old, new):
    # Publish only model updates for the same location and forecast hour.
    if None in old or None in new:
        return
    if (
        not any(abs(a - b) >= limit for a, b, limit in zip(old, new, (3, 0.03, 0.1)))
        and assess_checkpoint(WeatherData(*old), 0).level
        == assess_checkpoint(WeatherData(*new), 0).level
    ):
        return
    key = f"road-weather:{round(cp.lat * 10)}:{round(cp.lon * 10)}"
    cache.set(key, dict(values=new, at=cp.eta.isoformat(), key=key), 300)


def shared(route, load, after):
    keys = [f"road-weather:{y}:{x}" for y, x in cells(route)]
    updates = []
    for event in cache.get_many(keys).values():
        if (
            after - timedelta(hours=1)
            <= datetime.fromisoformat(event["at"])
            <= route.arrival_at + timedelta(hours=1)
        ):
            level = assess_checkpoint(WeatherData(*event["values"]), load).level.value
            updates.append({**event, "level": level})
    return updates


async def refresh(plan, start, load, active, elapsed):
    now = datetime.now(timezone.utc)
    offset = now - start - timedelta(seconds=elapsed) if active else timedelta()
    routes = [r for r in plan.routes if not active or r.id == active]
    if not routes:
        raise ValueError("Unknown route")
    for r in routes:
        r.arrival_at += offset
        for c in r.checkpoints:
            c.eta += offset
    base = now if active else start
    # Reuse the planning request's forecast window, including the heatmap.
    end = max(base + timedelta(hours=48), max(r.arrival_at for r in plan.routes))
    data = await fetch_forecasts_batch(
        [
            (c.lat, c.lon)
            for r in routes
            for c in r.checkpoints
            if not active or c.eta >= now - timedelta(seconds=30)
        ],
        base.date(),
        (end + timedelta(hours=1)).date(),
        monitor=True,
    )
    summaries = []
    for route in routes:
        for c in route.checkpoints:
            if active and c.eta < now - timedelta(seconds=30):
                continue
            fc = data.get((round(c.lat, 3), round(c.lon, 3)))
            values = get_weather_at_time(fc, c.eta)
            before = (c.wind_mph, c.rain_in_hr, c.snow_in_hr)
            # Compare successive readings for this point and the same forecast hour.
            slot = int((c.eta.timestamp() + 1800) // 3600)
            k = f"reading:{c.lat:.3f}:{c.lon:.3f}:{slot}"
            prior = cache.get(k, None if active else before)
            if prior:
                publish(c, prior, values)
            if None not in values:
                cache.set(k, values, 3600)
            c.wind_mph, c.rain_in_hr, c.snow_in_hr = values
            if None in values:
                c.risk_level = "Unknown"
                c.risk_reasons = ["Forecast unavailable"]
            else:
                risk = assess_checkpoint(WeatherData(*values), load)
                c.risk_level = risk.level.value
                c.risk_reasons = risk.reasons
        summary = calculate_route_risk_miles(
            [asdict(c) for c in route.checkpoints], route.distance_miles
        )
        summary.route_id = route.id
        summary.duration = route.duration_hours
        summaries.append(summary)
        for key in (
            "low_miles",
            "moderate_miles",
            "high_miles",
            "severe_miles",
            "no_travel_miles",
            "is_eligible",
            "eligibility_reason",
        ):
            setattr(route, key, getattr(summary, key))
        route.weighted_risk_avg = summary.weighted_avg
    winner, reason = rank_routes(summaries)
    return dict(
        checked=now.isoformat(),
        recommended_route_id=winner,
        recommendation_reason=reason,
        routes=[
            dict(
                id=r.id,
                arrival_at=r.arrival_at.isoformat(),
                checkpoints=[serialize_checkpoint(c) for c in r.checkpoints],
                **{
                    k: getattr(r, k)
                    for k in (
                        "low_miles",
                        "moderate_miles",
                        "high_miles",
                        "severe_miles",
                        "no_travel_miles",
                        "weighted_risk_avg",
                        "is_eligible",
                        "eligibility_reason",
                    )
                },
            )
            for r in routes
        ],
    )
