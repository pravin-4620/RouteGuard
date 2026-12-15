"""Spatially deduplicated corridor forecast, one frame per hour."""

from datetime import timedelta

from .risk import WeatherData, assess_checkpoint
from .weather import fetch_forecasts_batch, get_weather_at_time


async def frames(plan, start, load):
    cells = {}
    for route in plan.routes:
        path = route.geometry["coordinates"]
        for lon, lat in path[:: max(1, len(path) // 24)] + [path[-1]]:
            for shift in (-0.08, 0, 0.08):
                key = (round((lat + shift) * 12), round(lon * 12))
                cells.setdefault(key, (round(lat + shift, 3), round(lon, 3)))
    coords = list(cells.values())
    coords = coords[:: max(1, (len(coords) + 119) // 120)]
    coords = list(
        dict.fromkeys(
            coords
            + [
                (round(c.lat, 3), round(c.lon, 3))
                for r in plan.routes
                for c in r.checkpoints
            ]
        )
    )
    forecasts = await fetch_forecasts_batch(
        coords,
        start.date(),
        (
            start
            + timedelta(hours=max(48, max(r.duration_hours for r in plan.routes)) + 1)
        ).date(),
    )
    hours = []
    for h in range(49):
        time = start + timedelta(hours=h)
        points = []
        for p, fc in forecasts.items():
            values = get_weather_at_time(fc, time)
            if None in values:
                continue
            level = assess_checkpoint(WeatherData(*values), load).level.value
            points.append(
                dict(
                    lat=p[0],
                    lon=p[1],
                    risk_level=level,
                    wind_mph=round(values[0], 1),
                    rain_in_hr=round(values[1], 3),
                    snow_in_hr=round(values[2], 2),
                )
            )
        hours.append(dict(hour=h, points=points))
    return dict(reference_time=start.isoformat(), total=len(coords), hourly_data=hours)
