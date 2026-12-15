"""
Weather service using Open-Meteo API.

Open-Meteo is free and requires no API key. It provides:
- wind_speed_10m: Wind speed at 10m in km/h
- rain: Rain in mm
- snowfall: Snowfall in cm

We convert to mph and inches for the risk calculations.
"""

import asyncio
import hashlib
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import httpx
from django.core.cache import cache

logger = logging.getLogger(__name__)


# Conversion constants
KM_H_TO_MPH = 0.621371
MM_TO_INCHES = 0.0393701
CM_TO_INCHES = 0.393701

OPEN_METEO_BASE_URL = "https://api.open-meteo.com/v1"

# Rate limiting
MAX_CONCURRENT_REQUESTS = 5
REQUEST_TIMEOUT = 15.0
RETRY_AFTER_DEFAULT = 60  # seconds


@dataclass
class HourlyForecast:
    """Hourly weather forecast for a location."""

    time: datetime  # UTC
    wind_mph: float | None
    rain_in_hr: float | None
    snow_in_hr: float | None


@dataclass
class LocationForecast:
    """Complete forecast for a location."""

    latitude: float
    longitude: float
    hourly: list[HourlyForecast]
    issued_at: datetime | None = None


def _make_cache_key(lat: float, lon: float, start_date, end_date) -> str:
    """Generate a cache key for weather data."""
    key_str = f"weather_{lat:.4f}_{lon:.4f}_{start_date}_{end_date}"
    return hashlib.md5(key_str.encode()).hexdigest()


def _parse_open_meteo_response(data: dict) -> list[HourlyForecast]:
    """Parse Open-Meteo API response into hourly forecasts."""
    hourly_data = data.get("hourly", {})
    times = hourly_data.get("time", [])
    wind_speeds = hourly_data.get("wind_speed_10m", [])
    rains = hourly_data.get("rain", [])
    snowfalls = hourly_data.get("snowfall", [])

    forecasts = []
    for i, time_str in enumerate(times):
        try:
            # Parse ISO format time (e.g., "2026-12-16T08:00")
            time_utc = datetime.fromisoformat(time_str.replace("Z", "+00:00"))
            if time_utc.tzinfo is None:
                time_utc = time_utc.replace(tzinfo=timezone.utc)
        except (ValueError, AttributeError):
            continue

        wind_kmh = wind_speeds[i] if i < len(wind_speeds) else None
        rain_mm = rains[i] if i < len(rains) else None
        snow_cm = snowfalls[i] if i < len(snowfalls) else None

        forecasts.append(
            HourlyForecast(
                time=time_utc,
                wind_mph=wind_kmh * KM_H_TO_MPH if wind_kmh is not None else None,
                rain_in_hr=rain_mm * MM_TO_INCHES if rain_mm is not None else None,
                snow_in_hr=snow_cm * CM_TO_INCHES if snow_cm is not None else None,
            )
        )

    return forecasts


def backoff_seconds(header):
    """Accept delay seconds or an HTTP date, with a one-minute fallback."""
    try:
        return max(1, int(header))
    except (TypeError, ValueError):
        try:
            return max(
                1,
                int(
                    (
                        parsedate_to_datetime(header) - datetime.now(timezone.utc)
                    ).total_seconds()
                )
                + 1,
            )
        except (TypeError, ValueError, OverflowError):
            return 60


async def request_forecast(client, url, **kwargs):
    # Retry a transient upstream failure once within the batch deadline.
    for attempt in range(2):
        if cache.get("weather-backoff"):
            return None
        try:
            response = await client.get(url, **kwargs)
            if response.status_code == 429 or (
                response.status_code == 503 and "Retry-After" in response.headers
            ):
                cache.set(
                    "weather-backoff",
                    True,
                    backoff_seconds(response.headers.get("Retry-After")),
                )
                return None
            if response.status_code < 500 or attempt:
                return response
        except httpx.TransportError:
            if attempt:
                raise
        await asyncio.sleep(0.35)


async def fetch_forecasts_batch(
    coordinates,
    start_date=None,
    end_date=None,
    timezone="UTC",
    *,
    monitor=False,
):
    from datetime import timezone as tz

    start = start_date or datetime.now(tz.utc).date()
    end = end_date or start + timedelta(days=4)
    coords = list(dict.fromkeys((round(x, 3), round(y, 3)) for x, y in coordinates))
    end = min(end, datetime.now(tz.utc).date() + timedelta(days=15))
    if start > end:
        return {}
    keys = {p: _make_cache_key(*p, start, end) for p in coords}
    known = cache.get_many(list(keys.values()))
    out = {p: known[k] for p, k in keys.items() if k in known}
    missing = [p for p in coords if p not in out]
    if cache.get("weather-backoff"):
        return out
    # Roll one fresh reading into the shared cache per tick across open trips.
    # Keep prior readings until normal expiry if a proactive fetch fails.
    if monitor and not missing and out:
        oldest = min(
            out, key=lambda p: out[p].issued_at or datetime.min.replace(tzinfo=tz.utc)
        )
        issued = out[oldest].issued_at
        if (
            issued
            and (datetime.now(tz.utc) - issued).total_seconds() >= 9
            and cache.add("monitor-slot", True, 9)
        ):
            missing.append(oldest)
    if not missing:
        return out
    semaphore = asyncio.Semaphore(2)
    async with httpx.AsyncClient(timeout=4.5) as client:

        async def fetch(group):
            async with semaphore:
                if cache.get("weather-backoff"):
                    return
                try:
                    r = await request_forecast(
                        client,
                        OPEN_METEO_BASE_URL + "/forecast",
                        params=dict(
                            latitude=",".join(str(p[0]) for p in group),
                            longitude=",".join(str(p[1]) for p in group),
                            hourly="wind_speed_10m,rain,snowfall",
                            timezone="UTC",
                            wind_speed_unit="kmh",
                            precipitation_unit="mm",
                            start_date=start.isoformat(),
                            end_date=end.isoformat(),
                        ),
                    )
                    if r is None:
                        return
                    r.raise_for_status()
                    items = r.json()
                    if isinstance(items, dict):
                        items = [items]
                    if len(items) != len(group):
                        return
                    for p, item in zip(group, items):
                        hours = _parse_open_meteo_response(item)
                        if hours and all(
                            None not in (h.wind_mph, h.rain_in_hr, h.snow_in_hr)
                            for h in hours
                        ):
                            out[p] = LocationForecast(*p, hours, datetime.now(tz.utc))
                            cache.set(keys[p], out[p], 300)
                        elif hours and p not in out:
                            out[p] = LocationForecast(*p, hours, datetime.now(tz.utc))
                            cache.set(keys[p], out[p], 25)
                except (httpx.HTTPError, ValueError, TypeError, KeyError):
                    logger.warning("Forecast batch unavailable")

        tasks = [
            asyncio.create_task(fetch(missing[i : i + 40]))
            for i in range(0, len(missing), 40)
        ]
        _, pending = await asyncio.wait(tasks, timeout=10)
        for task in pending:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
    return out


def get_weather_at_time(forecast, target_time):
    if not forecast or not forecast.hourly:
        return None, None, None
    if target_time.tzinfo is None:
        target_time = target_time.replace(tzinfo=timezone.utc)
    idx = int(((target_time - forecast.hourly[0].time).total_seconds() + 1800) // 3600)
    if not 0 <= idx < len(forecast.hourly):
        return None, None, None
    obs = forecast.hourly[idx]
    if abs((obs.time - target_time).total_seconds()) > 1800:
        return None, None, None
    return obs.wind_mph, obs.rain_in_hr, obs.snow_in_hr
