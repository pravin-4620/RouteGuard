from dataclasses import replace
from datetime import datetime, timezone
from unittest.mock import AsyncMock

import httpx
import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from planner.services.ranking import calculate_route_risk_miles, rank_routes
from planner.services.weather import fetch_forecasts_batch


def payload():
    return dict(
        origin=dict(label="Chennai", lat=13.0827, lon=80.2707),
        destination=dict(label="Bengaluru", lat=12.9716, lon=77.5946),
        departure_timezone="Asia/Kolkata",
        departure_at="2026-12-16T08:00:00+05:30",
        load_lb=35000,
        interval_miles=25,
    )


def test_offline_contract_and_slider(monkeypatch):
    def offline(*args, **kwargs):
        raise AssertionError("Unexpected network call")

    monkeypatch.setattr(httpx.AsyncClient, "get", offline)
    from django.contrib.auth.models import User

    client = APIClient()
    client.force_authenticate(User(pk=1))
    for _ in range(2):
        plan = client.post("/api/routes/plan/", payload(), format="json").json()
        assert len(plan["routes"]) == 3 and plan["data_source"] == "live"
        assert plan["routes"][0]["checkpoints"][0]["eta"].startswith("2026-12-16T02:30")
        frames = client.get("/api/routes/" + plan["plan_id"] + "/forecast/").json()[
            "hourly_data"
        ]
        assert (
            len(frames) == 49
            and frames[0]["points"] != frames[24]["points"] != frames[48]["points"]
        )


@pytest.mark.asyncio
async def test_cache_and_batches(monkeypatch):
    cache.clear()
    now = datetime.now(timezone.utc).date().isoformat()
    response = httpx.Response(
        200,
        request=httpx.Request("GET", "https://example.org"),
        json=[
            {
                "hourly": {
                    "time": [now + "T08:00"],
                    "wind_speed_10m": [10],
                    "rain": [25.4],
                    "snowfall": [2.54],
                }
            }
        ]
        * 2,
    )
    get = AsyncMock(return_value=response)
    monkeypatch.setattr(httpx.AsyncClient, "get", get)
    for _ in range(2):
        data = await fetch_forecasts_batch([(1, 1), (1, 1), (2, 2)], timezone="UTC")
        assert len(data) == 2
        assert data[(1, 1)].hourly[0].snow_in_hr == pytest.approx(1, abs=0.001)
    assert get.await_count == 1
    cache.clear()


@pytest.mark.asyncio
async def test_rate_limit(monkeypatch):
    cache.clear()
    get = AsyncMock(return_value=httpx.Response(429, headers={"Retry-After": "60"}))
    monkeypatch.setattr(httpx.AsyncClient, "get", get)
    for _ in range(2):
        assert not await fetch_forecasts_batch([(1, 2)])
    assert get.await_count == 1
    cache.clear()


def test_missing_rain_and_duration_tie():
    a = dict(mile=0, risk_level="Low", wind_mph=12, rain_in_hr=0, snow_in_hr=0)
    assert not calculate_route_risk_miles(
        [a, dict(a, mile=25, rain_in_hr=None)], 25
    ).is_eligible
    r = calculate_route_risk_miles([a, dict(a, mile=25)], 25)
    assert (
        rank_routes(
            [
                replace(r, route_id="slow", duration=3),
                replace(r, route_id="fast", duration=2, total_miles=50),
            ]
        )[0]
        == "fast"
    )


@pytest.mark.django_db
def test_account_and_ownership(django_user_model):
    a = APIClient()
    signup = dict(
        action="signup",
        username="trucktester",
        password1="Testing_2919!x",
        password2="Testing_2919!x",
        is_staff=True,
    )
    assert a.post("/api/account/", signup, format="json").json()["staff"] is False
    assert a.post("/api/account/", signup, format="json").status_code == 400
    assert a.get("/admin/").status_code == 302
    pk = a.post(
        "/api/trips/", dict(name="test", inputs=payload()), format="json"
    ).json()["id"]
    path = f"/api/trips/{pk}/"
    b = APIClient()
    assert b.get("/api/trips/").status_code == 403
    b.force_login(django_user_model.objects.create_user("other"))
    assert b.get("/api/trips/").json() == []
    assert b.delete(path).status_code == 404
    assert b.patch(path, {"name": "no"}, format="json").status_code == 404
    assert a.patch(path, {"name": "home"}, format="json").status_code == 200
    assert a.delete(path).status_code == 200
    a.post("/api/account/", {"action": "logout"}, format="json")
    assert a.get("/api/trips/").status_code == 403
    b.force_login(django_user_model.objects.create_superuser("staff"))
    assert b.get("/admin/").status_code == 200


@pytest.mark.asyncio
async def test_transient_provider_recovery():
    from planner.services.weather import backoff_seconds, request_forecast

    cache.clear()
    client = AsyncMock()
    client.get.side_effect = [httpx.ConnectError("offline"), httpx.Response(200)]
    assert (await request_forecast(client, "https://example.org")).status_code == 200
    assert client.get.await_count == 2
    assert backoff_seconds("invalid") == 60
    assert backoff_seconds("120") == 120
    assert backoff_seconds("Wed, 21 Oct 2015 07:28:00 GMT") == 1
