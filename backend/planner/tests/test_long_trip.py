from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from rest_framework.test import APIClient

from planner.services import routing
from planner.services.checkpoints import Coordinate


@pytest.mark.asyncio
async def test_limit_and_connected_legs(settings):
    settings.VALHALLA_URL = "https://example.test/route"
    a = dict(lat=41.85003, lon=-87.65005)
    b = dict(lat=37.77493, lon=-122.41942)
    calls = []

    def respond(url, params, headers):
        import json

        body = json.loads(params["json"])
        assert body["costing"] == "truck"
        calls.append(body)
        if len(calls) == 1:
            return httpx.Response(400, json={"error_code": 154})
        shape = routing.polyline.encode(
            [(p["lat"], p["lon"]) for p in body["locations"]], 6
        )
        leg = dict(
            shape=shape,
            summary={"time": 100},
            maneuvers=[
                dict(
                    begin_shape_index=0,
                    end_shape_index=1,
                    time=100,
                    instruction="Drive",
                ),
                dict(
                    begin_shape_index=1, end_shape_index=1, time=0, instruction="Arrive"
                ),
            ],
        )
        return httpx.Response(
            200, request=httpx.Request("GET", url), json={"trip": {"legs": [leg]}}
        )

    client = SimpleNamespace(get=AsyncMock(side_effect=respond))
    (result,) = await routing.find_options(client, a, b, "valhalla")
    assert len(calls) == 4
    assert len(result.stops) == 2
    assert result.geometry[0] == Coordinate(**a)
    assert result.geometry[-1] == Coordinate(**b)
    assert result.segment_times == pytest.approx([100] * 3)
    assert result.duration_seconds == 300
    assert [s["index"] for s in result.directions] == [0, 1, 2, 3]


def test_reject_disconnected_legs():
    leg = routing.road([Coordinate(1, 1), Coordinate(1, 2)], 100, [])
    assert routing.join_legs([leg, leg], [dict(label="Stop")]) is None


def test_distance_limit_response(monkeypatch):
    monkeypatch.setattr(
        "planner.views.plan_trip", AsyncMock(side_effect=routing.DistanceLimit())
    )
    client = APIClient()
    client.force_authenticate(user=SimpleNamespace(pk=1, is_authenticated=True))
    response = client.post(
        "/api/routes/plan/",
        dict(
            origin=dict(label="A", lat=10, lon=10),
            destination=dict(label="B", lat=50, lon=120),
            departure_at="2026-12-15T10:00:00Z",
        ),
        format="json",
    )
    assert response.status_code == 422
    assert "distance limit" in response.data["error"]
