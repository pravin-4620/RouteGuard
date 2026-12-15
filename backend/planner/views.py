import asyncio

import httpx
from django.core.cache import cache
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .serializers import TripPlanRequestSerializer
from .services.corridor import frames
from .services.geocoding import search_locations
from .services.planning import get_cached_plan, plan_trip, serialize_plan
from .services.routing import DistanceLimit

DISTANCE_MESSAGE = "This trip exceeds the truck router’s distance limit and automatic stops could not connect it. Plan shorter legs using an intermediate city."


@api_view(["GET"])
def location_search(request):
    query = request.query_params.get("q", "").strip()[:100]
    return Response(
        {
            "candidates": search_locations(query) if len(query) > 1 else [],
        }
    )


@api_view(["POST"])
def plan_routes(request):
    serializer = TripPlanRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    args = serializer.validated_data
    try:
        plan = asyncio.run(plan_trip(**args, owner_id=request.user.pk))
    except DistanceLimit:
        return Response({"error": DISTANCE_MESSAGE}, status=422)
    except (httpx.HTTPError, ValueError, KeyError, IndexError):
        return Response(
            {
                "error": "No truck route returned. Check road connectivity, try a shorter trip or retry shortly."
            },
            status=503,
        )
    if not plan.routes:
        return Response(
            {"error": "No connected truck route found. Choose different locations."},
            status=422,
        )
    return Response(serialize_plan(plan))


@api_view(["GET"])
def route_forecast(request, plan_id):
    context = get_cached_plan(plan_id, request.user.pk)
    if not context:
        return Response({"error": "Plan expired. Please compare again."}, status=404)
    key = "frames:" + plan_id
    result = cache.get(key)
    if not result:
        result = asyncio.run(frames(*context))
        if any(h["points"] for h in result["hourly_data"]):
            complete = all(
                len(h["points"]) == result["total"] for h in result["hourly_data"]
            )
            cache.set(key, result, 300 if complete else 25)
    return Response(result)


@api_view(["GET"])
def watch(request, plan_id):
    from datetime import datetime, timezone

    from .services.watch import refresh, shared

    context = get_cached_plan(plan_id, request.user.pk)
    if not context:
        return Response({"error": "Trip expired. Plan it again."}, status=404)
    plan, start, load = context
    active = request.GET.get("active", "")
    route = next((r for r in plan.routes if r.id == request.GET.get("route")), None)
    if not route or active not in ("", route.id) or plan.data_source != "live":
        return Response({"error": "Choose a live route."}, status=400)
    try:
        elapsed = max(
            0, min(route.duration_hours * 3600, int(request.GET.get("elapsed", 0)))
        )
    except ValueError:
        return Response(status=400)
    cache.touch("plan_" + plan_id, 86400)
    result = asyncio.run(refresh(plan, start, load, active, elapsed))
    result["events"] = shared(
        route, load, datetime.now(timezone.utc) if active else start
    )
    return Response(result)


@api_view(["POST"])
def reroute(request, plan_id):
    from datetime import datetime, timezone

    from .serializers import RerouteRequestSerializer
    from .services.checkpoints import Coordinate, haversine_distance

    context = get_cached_plan(plan_id, request.user.pk)
    if not context:
        return Response({"error": "Trip expired. Plan a new route."}, status=404)
    plan, _, load = context
    form = RerouteRequestSerializer(data=request.data)
    form.is_valid(raise_exception=True)
    args = form.validated_data
    road = next((r for r in plan.routes if r.id == args["route"]), None)
    if not road or plan.data_source != "live":
        return Response({"error": "Select a live route."}, status=400)
    if any(i >= len(road.checkpoints) for i in args["hazards"]):
        return Response({"error": "Checkpoints changed. Refresh the trip."}, status=400)
    origin = args["origin"]
    hazard_points = [
        (road.checkpoints[i].lat, road.checkpoints[i].lon) for i in args["hazards"]
    ]
    dest = road.checkpoints[-1]
    if (
        haversine_distance(
            Coordinate(origin["lat"], origin["lon"]), Coordinate(dest.lat, dest.lon)
        )
        < 0.06
    ):
        return Response({"error": "Already near destination."}, status=422)
    try:
        new = asyncio.run(
            asyncio.wait_for(
                plan_trip(
                    origin,
                    dict(lat=dest.lat, lon=dest.lon, timezone=road.arrival_timezone),
                    datetime.now(timezone.utc),
                    origin.get("timezone", "UTC"),
                    load,
                    10 if hazard_points else args["interval_miles"],
                    recovery=hazard_points,
                    owner_id=request.user.pk,
                ),
                timeout=26,
            )
        )
    except DistanceLimit:
        return Response({"error": DISTANCE_MESSAGE}, status=422)
    except (TimeoutError, httpx.HTTPError, ValueError, KeyError, IndexError):
        return Response(
            {"error": "Route service unavailable. Retrying shortly."}, status=503
        )
    candidates = [
        r
        for r in new.routes
        if r.is_eligible
        and r.checkpoints
        and all(c.risk_level in ("Low", "Moderate", "High") for c in r.checkpoints)
        and haversine_distance(
            Coordinate(origin["lat"], origin["lon"]),
            Coordinate(r.checkpoints[0].lat, r.checkpoints[0].lon),
        )
        < 0.09
    ]
    if not candidates:
        return Response(
            {
                "error": "No truck detour with complete forecasts and no severe checkpoints. Guidance paused."
            },
            status=422,
        )
    best = min(
        candidates,
        key=lambda r: (
            r.severe_miles,
            r.high_miles,
            r.weighted_risk_avg,
            r.duration_hours,
            r.id,
        ),
    )
    new.recommended_route_id = best.id
    new.recommendation_reason = (
        "Updated from your location using current forecast and travel time."
    )
    return Response(serialize_plan(new))
