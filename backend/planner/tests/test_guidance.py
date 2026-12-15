from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from planner.services import routing, watch
from planner.services.checkpoints import Coordinate
from planner.services.planning import plan_trip
from planner.services.risk import WeatherData, assess_checkpoint
from planner.services.weather import HourlyForecast, LocationForecast


def option(y, seconds=100):
    return routing.road(
        [Coordinate(10, 10), Coordinate(y, 10.5), Coordinate(10, 11)], seconds, []
    )


@pytest.mark.asyncio
async def test_recover_third(monkeypatch):
    a, b, c = option(10), option(10.1), option(9.9)
    stub = AsyncMock(side_effect=[[a, b], [a, option(10, 101), option(9.8, 500)], [c]])
    monkeypatch.setattr(routing, "valhalla", stub)
    assert await routing.find_options(
        None, dict(lat=10, lon=10), dict(lat=10, lon=11), "valhalla"
    ) == [a, b, c]


@pytest.mark.asyncio
async def test_no_fake_third(monkeypatch):
    stub = AsyncMock(return_value=[option(10), option(10)])
    monkeypatch.setattr(routing, "valhalla", stub)
    result = await routing.find_options(
        None, dict(lat=10, lon=10), dict(lat=10, lon=11), "valhalla"
    )
    assert len(result) == 1 and stub.await_count <= 5


@pytest.mark.parametrize(
    "w,lb,r,s,level",
    [
        (25, 0, 0, 0, "Moderate"),
        (35, 40000, 0, 0, "High"),
        (35, 40001, 0, 0, "Severe"),
        (45, 30000, 0, 0, "Severe"),
        (45, 30001, 0, 0, "No Travel"),
        (55, 0, 0, 0, "No Travel"),
        (0, 0, 0.25, 0, "High"),
        (0, 0, 0.50, 0, "Severe"),
        (0, 0, 1, 0, "Severe"),
        (0, 0, 1.001, 0, "No Travel"),
        (0, 0, 0, 1, "High"),
        (0, 0, 0, 2, "Severe"),
        (0, 0, 0, 3, "Severe"),
        (0, 0, 0, 3.01, "No Travel"),
    ],
)
def test_pdf(w, lb, r, s, level):
    assert assess_checkpoint(WeatherData(w, r, s), lb).level.value == level


def test_shared_event_is_filtered_and_rerated():
    cache.clear()
    now = datetime.now(timezone.utc)
    watch.publish(SimpleNamespace(eta=now, lat=13, lon=80), (10, 0, 0), (48, 0, 0))
    r = SimpleNamespace(
        geometry={"coordinates": [[80, 13]]}, arrival_at=now + timedelta(hours=1)
    )
    assert watch.shared(r, 35000, now)[0]["level"] == "No Travel"
    assert watch.shared(r, 5000, now)[0]["level"] == "Severe"
    assert not watch.shared(r, 5000, now + timedelta(hours=4))
    r.geometry = {"coordinates": [[77, 12]]}
    assert not watch.shared(r, 35000, now)
    cache.clear()


def test_active_change_reaches_other_plan(monkeypatch):
    import asyncio

    cache.clear()
    now = datetime.now(timezone.utc)
    args = dict(
        origin=dict(lat=13.0827, lon=80.2707),
        destination=dict(lat=12.9716, lon=77.5946),
        departure_at=now,
        departure_timezone="Asia/Kolkata",
        load_lb=35000,
        interval_miles=25,
    )
    wind = 10

    async def forecasts(points, *args, **kwargs):
        hours = [
            HourlyForecast(now + timedelta(hours=h), wind, 0, 0) for h in range(24)
        ]
        return {
            (round(y, 3), round(x, 3)): LocationForecast(y, x, hours) for y, x in points
        }

    monkeypatch.setattr(watch, "fetch_forecasts_batch", forecasts)

    def create():
        p = asyncio.run(plan_trip(**args, owner_id=1))
        p.data_source = "live"
        cache.set("plan_" + p.plan_id, (p, now, 35000))
        return "/api/routes/" + p.plan_id + "/watch/?route=route-a"

    a, b = create(), create()
    from django.contrib.auth.models import User

    client = APIClient()
    client.force_authenticate(User(pk=1))
    url = a + "&active=route-a&elapsed=0"
    assert client.get(url).json()["routes"][0]["is_eligible"]
    client.get(b)
    wind = 50
    assert not client.get(url).json()["routes"][0]["is_eligible"]
    assert client.get(b).json()["events"][0]["level"] == "No Travel"
    cache.clear()


def test_hazard_between_polyline_vertices():
    assert not routing.clears_hazards(option(10), [(10, 10.25)])
    assert routing.clears_hazards(option(10), [(10.1, 10.25)])


def test_live_watch_recommends_again_after_weather_change(monkeypatch):
    import asyncio

    from django.core.cache import caches

    from planner.services.planning import get_cached_plan

    now = datetime.now(timezone.utc)
    plan = asyncio.run(
        plan_trip(
            dict(lat=13.0827, lon=80.2707),
            dict(lat=12.9716, lon=77.5946),
            now,
            "Asia/Kolkata",
            35000,
            25,
            owner_id=1,
        )
    )
    plan.data_source = "live"
    key = "plan_" + plan.plan_id
    caches["plans"].set(key, (plan, now, 35000))
    cache.delete(key)
    assert get_cached_plan(plan.plan_id, 1)[0].plan_id == plan.plan_id
    hazard = set()

    async def forecasts(points, *args, **kwargs):
        result = {}
        for y, x in points:
            point = round(y, 3), round(x, 3)
            wind = 50 if point in hazard else 10
            hours = [
                HourlyForecast(now + timedelta(hours=h), wind, 0, 0) for h in range(24)
            ]
            result[point] = LocationForecast(y, x, hours)
        return result

    monkeypatch.setattr(watch, "fetch_forecasts_batch", forecasts)
    url = "/api/routes/" + plan.plan_id + "/watch/?route=route-a"
    from django.contrib.auth.models import User

    client = APIClient()
    client.force_authenticate(User(pk=1))
    first = client.get(url).json()["recommended_route_id"]
    coords = {
        r.id: {(round(c.lat, 3), round(c.lon, 3)) for c in r.checkpoints}
        for r in plan.routes
    }
    hazard.update(
        coords[first].difference(*(pts for rid, pts in coords.items() if rid != first))
    )
    result = client.get(url).json()
    assert result["recommended_route_id"] not in (first, None)
    assert not next(r for r in result["routes"] if r["id"] == first)["is_eligible"]
    hazard.clear()
    assert client.get(url).json()["recommended_route_id"] == first
    caches["plans"].delete(key)
    cache.clear()
