"""Isolate recorded geometry and deterministic forecasts from production."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import pytest
from planner.services import corridor, planning, routing, weather


@pytest.fixture(autouse=True)
def recorded_routes(request, monkeypatch, settings):
    if not (
        request.module.__name__.endswith("test_api")
        or request.node.name
        in {
            "test_offline_contract_and_slider",
            "test_active_change_reaches_other_plan",
            "test_live_watch_recommends_again_after_weather_change",
        }
    ):
        return
    settings.CACHES = {
        **settings.CACHES,
        "plans": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "test-plans",
        },
    }

    async def roads(*args, **kwargs):
        data = json.loads(
            Path(__file__).with_name("fixtures").joinpath("chennai.json").read_text()
        )
        return [routing.decode(**item) for item in data]

    async def forecasts(coords, start_date, end_date, **kwargs):
        start = datetime.combine(start_date, datetime.min.time(), tzinfo=timezone.utc)
        hours = [
            weather.HourlyForecast(start + timedelta(hours=i), 10 + i / 5, 0, 0)
            for i in range(24 * ((end_date - start_date).days + 1))
        ]
        return {
            (round(y, 3), round(x, 3)): weather.LocationForecast(y, x, hours, start)
            for y, x in coords
        }

    monkeypatch.setattr(routing, "find_options", roads)
    for module in (planning, corridor):
        monkeypatch.setattr(module, "fetch_forecasts_batch", forecasts)
