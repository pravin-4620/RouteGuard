"""
Tests for API endpoints.
"""

import pytest
from rest_framework.test import APIClient


@pytest.fixture
def api_client():
    from django.contrib.auth.models import User

    client = APIClient()
    client.force_authenticate(User(pk=1))
    return client


class TestHealthEndpoint:
    """Test health check endpoint."""

    def test_health_check(self, api_client):
        """Health endpoint returns healthy status."""
        response = api_client.get("/api/health/")

        assert response.status_code == 200
        assert response.json()["status"] == "healthy"


class TestLocationSearch:
    """Test location search endpoint."""

    def test_search_chicago(self, api_client):
        """Search for Chicago returns results."""
        response = api_client.get("/api/locations/?q=Chicago")

        assert response.status_code == 200
        data = response.json()
        assert "candidates" in data
        assert len(data["candidates"]) > 0

    def test_search_empty_query(self, api_client):
        """Empty query returns empty results."""
        response = api_client.get("/api/locations/?q=")

        assert response.status_code == 200
        data = response.json()
        assert data["candidates"] == []

    def test_search_short_query(self, api_client):
        """Short query returns empty results."""
        response = api_client.get("/api/locations/?q=C")

        assert response.status_code == 200
        data = response.json()
        assert data["candidates"] == []


class TestRoutePlanning:
    """Test route planning endpoint."""

    def test_plan_trip_valid(self, api_client):
        """Valid trip planning request."""
        payload = {
            "origin": {"label": "Chicago, IL", "lat": 41.8781, "lon": -87.6298},
            "destination": {"label": "New York, NY", "lat": 40.7128, "lon": -74.0060},
            "departure_at": "2026-12-16T08:00:00-06:00",
            "departure_timezone": "America/Chicago",
            "load_lb": 35000,
            "interval_miles": 25,
        }

        response = api_client.post("/api/routes/plan/", payload, format="json")

        assert response.status_code == 200
        data = response.json()

        assert "plan_id" in data
        assert "routes" in data
        assert len(data["routes"]) >= 1

        # Check route structure
        route = data["routes"][0]
        assert "id" in route
        assert "distance_miles" in route
        assert "duration_hours" in route
        assert "checkpoints" in route
        assert "geometry" in route

        # Check checkpoints
        assert len(route["checkpoints"]) > 0
        cp = route["checkpoints"][0]
        assert "lat" in cp
        assert "lon" in cp
        assert "mile" in cp
        assert "risk_level" in cp

    def test_plan_trip_same_locations(self, api_client):
        """Same origin and destination returns error."""
        payload = {
            "origin": {"label": "Chicago, IL", "lat": 41.8781, "lon": -87.6298},
            "destination": {"label": "Chicago, IL", "lat": 41.8781, "lon": -87.6298},
            "departure_at": "2026-12-16T08:00:00-06:00",
            "departure_timezone": "America/Chicago",
            "load_lb": 35000,
            "interval_miles": 25,
        }

        response = api_client.post("/api/routes/plan/", payload, format="json")

        assert response.status_code == 400

    def test_plan_trip_missing_fields(self, api_client):
        """Missing required fields returns error."""
        payload = {
            "origin": {"label": "Chicago, IL", "lat": 41.8781, "lon": -87.6298},
            # Missing destination
            "departure_at": "2026-12-16T08:00:00-06:00",
        }

        response = api_client.post("/api/routes/plan/", payload, format="json")

        assert response.status_code == 400

    def test_plan_trip_intervals(self, api_client):
        """All interval options work."""
        for interval in [10, 25, 50]:
            payload = {
                "origin": {"label": "Chicago, IL", "lat": 41.8781, "lon": -87.6298},
                "destination": {
                    "label": "New York, NY",
                    "lat": 40.7128,
                    "lon": -74.0060,
                },
                "departure_at": "2026-12-16T08:00:00-06:00",
                "departure_timezone": "America/Chicago",
                "load_lb": 35000,
                "interval_miles": interval,
            }

            response = api_client.post("/api/routes/plan/", payload, format="json")

            assert response.status_code == 200


class TestForecastEndpoint:
    """Test forecast endpoint."""

    def test_forecast_not_found(self, api_client):
        """Non-existent plan returns 404."""
        response = api_client.get("/api/routes/nonexistent/forecast/")

        assert response.status_code == 404


def test_access_requires_login():
    client = APIClient()
    for path, method in [
        ("locations/?q=London", "get"),
        ("routes/plan/", "post"),
        ("routes/foo/watch/", "get"),
        ("routes/foo/forecast/", "get"),
        ("routes/foo/reroute/", "post"),
        ("trips/", "get"),
    ]:
        assert getattr(client, method)("/api/" + path).status_code == 403
    assert client.get("/api/account/").json()["username"] == ""


def test_only_owner_can_access_live_plan(api_client):
    from django.contrib.auth.models import User

    from .test_regressions import payload

    data = api_client.post("/api/routes/plan/", payload(), format="json").json()
    path = "/api/routes/" + data["plan_id"]
    other = APIClient()
    other.force_authenticate(User(pk=2))
    assert other.get(path + "/forecast/").status_code == 404
    assert other.get(path + "/watch/?route=route-a").status_code == 404
    assert other.post(path + "/reroute/").status_code == 404
