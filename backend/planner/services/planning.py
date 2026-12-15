"""
Trip planning orchestration service.

Coordinates geocoding, routing, checkpoint generation, weather fetching,
and risk assessment to produce a complete trip plan.
"""

import logging
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from django.core.cache import cache, caches

from .checkpoints import generate_checkpoints_with_etas
from .ranking import RouteRiskSummary, calculate_route_risk_miles, rank_routes
from .risk import WeatherData, assess_checkpoint
from .routing import calculate_routes, route_to_geojson
from .weather import fetch_forecasts_batch, get_weather_at_time

logger = logging.getLogger(__name__)


@dataclass
class CheckpointResult:
    """Complete checkpoint data for API response."""

    lat: float
    lon: float
    mile: float
    eta: datetime
    eta_timezone: str
    wind_mph: float | None
    rain_in_hr: float | None
    snow_in_hr: float | None
    risk_level: str
    risk_reasons: list[str]


@dataclass
class RouteResult:
    """Complete route data for API response."""

    id: str
    label: str
    distance_miles: float
    duration_hours: float
    arrival_at: datetime
    arrival_timezone: str
    low_miles: float
    moderate_miles: float
    high_miles: float
    severe_miles: float
    no_travel_miles: float
    weighted_risk_avg: float
    is_eligible: bool
    eligibility_reason: str | None
    checkpoints: list[CheckpointResult]
    geometry: dict
    directions: list


@dataclass
class TripPlan:
    """Complete trip plan with routes and recommendation."""

    plan_id: str
    data_source: str
    forecast_issued_at: datetime | None
    routes: list[RouteResult]
    recommended_route_id: str | None
    recommendation_reason: str | None
    warnings: list[str]
    owner_id: int | None = None


async def plan_trip(
    origin: dict,
    destination: dict,
    departure_at: datetime,
    departure_timezone: str,
    load_lb: float,
    interval_miles: int,
    recovery=None,
    *,
    owner_id: int,
) -> TripPlan:
    """
    Plan a complete trip with route alternatives and weather analysis.

    Args:
        origin: Dict with label, lat, lon
        destination: Dict with label, lat, lon
        departure_at: Departure datetime with timezone
        departure_timezone: IANA timezone name
        load_lb: Cargo weight in pounds
        interval_miles: Checkpoint interval (10, 25, or 50)

    Returns:
        TripPlan with all route alternatives and recommendations
    """
    plan_id = f"plan_{uuid.uuid4().hex}"
    warnings = []

    data_source = "live"

    # Ensure departure_at is timezone-aware
    if departure_at.tzinfo is None:
        try:
            tz = ZoneInfo(departure_timezone)
            departure_at = departure_at.replace(tzinfo=tz)
        except Exception:
            departure_at = departure_at.replace(tzinfo=timezone.utc)

    # Convert to UTC for internal calculations
    departure_utc = departure_at.astimezone(timezone.utc)

    # Get routes
    route_result = await calculate_routes(
        origin["lat"],
        origin["lon"],
        destination["lat"],
        destination["lon"],
        **({"recovery": recovery} if recovery is not None else {}),
    )

    if not route_result.routes:
        return TripPlan(
            plan_id=plan_id,
            data_source=data_source,
            forecast_issued_at=None,
            routes=[],
            recommended_route_id=None,
            recommendation_reason="No routes found between locations",
            warnings=["Routing service returned no routes"],
        )

    stops = getattr(route_result.routes[0], "stops", ())
    if stops:
        warnings.append(
            "Long trip via "
            + " → ".join(stops)
            + ". Automatic intermediate stops may add detours. Stop time is excluded."
        )

    # Process each route
    route_results = []
    all_forecasts = {}

    # Collect all checkpoint coordinates across routes
    all_coordinates = []
    route_checkpoints = {}

    for route in route_result.routes:
        # Generate checkpoints
        checkpoints = generate_checkpoints_with_etas(
            route.geometry, route.segment_times, interval_miles
        )
        route_checkpoints[route.id] = checkpoints

        # Collect coordinates
        for cp in checkpoints:
            all_coordinates.append((cp["lat"], cp["lon"]))

    # Calculate forecast end date (max route duration + 48 hours for heatmap)
    max_duration_hours = max(r.duration_seconds for r in route_result.routes) / 3600
    forecast_end_date = (
        departure_utc + timedelta(hours=max(max_duration_hours, 48) + 1)
    ).date()

    # Fetch weather for all checkpoints (batched)
    all_forecasts = await fetch_forecasts_batch(
        all_coordinates,
        start_date=departure_utc.date(),
        end_date=forecast_end_date,
    )

    forecast_issued_at = datetime.now(timezone.utc)

    # Process each route with weather
    for route in route_result.routes:
        checkpoints = route_checkpoints[route.id]

        # Attach weather and risk to each checkpoint
        checkpoint_results = []
        for cp in checkpoints:
            # Calculate ETA in UTC
            eta_utc = departure_utc + timedelta(seconds=cp["cumulative_time_seconds"])

            # Get weather at checkpoint
            coord_key = (round(cp["lat"], 3), round(cp["lon"], 3))
            forecast = all_forecasts.get(coord_key)

            wind_mph, rain_in_hr, snow_in_hr = (None, None, None)
            if forecast:
                wind_mph, rain_in_hr, snow_in_hr = get_weather_at_time(
                    forecast, eta_utc
                )

            # Assess risk
            weather = WeatherData(
                wind_mph=wind_mph, rain_in_hr=rain_in_hr, snow_in_hr=snow_in_hr
            )
            assessment = assess_checkpoint(weather, load_lb)

            checkpoint_results.append(
                CheckpointResult(
                    lat=round(cp["lat"], 6),
                    lon=round(cp["lon"], 6),
                    mile=round(cp["mile"], 4),
                    eta=eta_utc,
                    eta_timezone=departure_timezone,
                    wind_mph=round(wind_mph, 1) if wind_mph is not None else None,
                    rain_in_hr=round(rain_in_hr, 3) if rain_in_hr is not None else None,
                    snow_in_hr=round(snow_in_hr, 2) if snow_in_hr is not None else None,
                    risk_level="Unknown"
                    if None in (wind_mph, rain_in_hr, snow_in_hr)
                    else assessment.level.value,
                    risk_reasons=["Incomplete forecast"]
                    if None in (wind_mph, rain_in_hr, snow_in_hr)
                    else assessment.reasons,
                )
            )

        # Calculate risk miles
        risk_summary = calculate_route_risk_miles(
            [asdict(cp) for cp in checkpoint_results], route.distance_miles
        )
        risk_summary.route_id = route.id

        # Calculate arrival time in UTC
        arrival_utc = departure_utc + timedelta(seconds=route.duration_seconds)

        route_results.append(
            RouteResult(
                id=route.id,
                label=route.label,
                distance_miles=route.distance_miles,
                duration_hours=route.duration_seconds / 3600,
                arrival_at=arrival_utc,
                arrival_timezone=destination.get("timezone") or departure_timezone,
                low_miles=risk_summary.low_miles,
                moderate_miles=risk_summary.moderate_miles,
                high_miles=risk_summary.high_miles,
                severe_miles=risk_summary.severe_miles,
                no_travel_miles=risk_summary.no_travel_miles,
                weighted_risk_avg=risk_summary.weighted_avg,
                is_eligible=risk_summary.is_eligible,
                eligibility_reason=risk_summary.eligibility_reason,
                checkpoints=checkpoint_results,
                geometry=route_to_geojson(route),
                directions=route.directions,
            )
        )

    # Rank routes
    summaries = []
    for rr in route_results:
        summary = RouteRiskSummary(
            route_id=rr.id,
            low_miles=rr.low_miles,
            moderate_miles=rr.moderate_miles,
            high_miles=rr.high_miles,
            severe_miles=rr.severe_miles,
            no_travel_miles=rr.no_travel_miles,
            total_miles=rr.distance_miles,
            weighted_avg=rr.weighted_risk_avg,
            has_no_travel=not rr.is_eligible
            and rr.eligibility_reason
            and "No Travel" in rr.eligibility_reason,
            has_incomplete_weather=not rr.is_eligible
            and rr.eligibility_reason
            and "unavailable" in rr.eligibility_reason,
            is_eligible=rr.is_eligible,
            duration=rr.duration_hours,
            eligibility_reason=rr.eligibility_reason,
        )
        summaries.append(summary)

    recommended_id, reason = rank_routes(summaries)

    if len(route_results) < 3:
        warnings.append("Fewer than three distinct routes available.")
    # Check for missing weather
    missing_weather = [
        r
        for r in route_results
        if not r.is_eligible
        and r.eligibility_reason
        and "unavailable" in r.eligibility_reason
    ]
    if missing_weather:
        warnings.append(f"Weather data unavailable for {len(missing_weather)} route(s)")

    # Cache the plan for forecast requests
    plan = TripPlan(
        plan_id=plan_id,
        data_source=data_source,
        forecast_issued_at=forecast_issued_at,
        routes=route_results,
        recommended_route_id=recommended_id,
        recommendation_reason=reason,
        warnings=warnings,
        owner_id=owner_id,
    )

    context = (plan, departure_utc, load_lb)
    cache.set(f"plan_{plan_id}", context, timeout=86400)
    await caches["plans"].aset(f"plan_{plan_id}", context)

    return plan


def get_cached_plan(
    plan_id: str, owner_id: int
) -> tuple[TripPlan, datetime, float] | None:
    """Retrieve a cached trip plan."""
    context = cache.get(f"plan_{plan_id}") or caches["plans"].get(f"plan_{plan_id}")
    return context if context and context[0].owner_id == owner_id else None


def serialize_plan(plan: TripPlan) -> dict:
    """Convert TripPlan to JSON-serializable dict."""
    return {
        "plan_id": plan.plan_id,
        "data_source": plan.data_source,
        "forecast_issued_at": plan.forecast_issued_at.isoformat()
        if plan.forecast_issued_at
        else None,
        "routes": [serialize_route(r) for r in plan.routes],
        "recommended_route_id": plan.recommended_route_id,
        "recommendation_reason": plan.recommendation_reason,
        "warnings": plan.warnings,
    }


def serialize_route(route: RouteResult) -> dict:
    """Convert RouteResult to JSON-serializable dict."""
    return {
        "id": route.id,
        "label": route.label,
        "distance_miles": route.distance_miles,
        "duration_hours": route.duration_hours,
        "arrival_at": route.arrival_at.isoformat(),
        "arrival_timezone": route.arrival_timezone,
        "low_miles": route.low_miles,
        "moderate_miles": route.moderate_miles,
        "high_miles": route.high_miles,
        "severe_miles": route.severe_miles,
        "no_travel_miles": route.no_travel_miles,
        "weighted_risk_avg": route.weighted_risk_avg,
        "is_eligible": route.is_eligible,
        "eligibility_reason": route.eligibility_reason,
        "checkpoints": [serialize_checkpoint(cp) for cp in route.checkpoints],
        "geometry": route.geometry,
        "directions": route.directions,
    }


def serialize_checkpoint(cp: CheckpointResult) -> dict:
    """Convert CheckpointResult to JSON-serializable dict."""
    return {
        "lat": cp.lat,
        "lon": cp.lon,
        "mile": cp.mile,
        "eta": cp.eta.isoformat(),
        "eta_timezone": cp.eta_timezone,
        "wind_mph": cp.wind_mph,
        "rain_in_hr": cp.rain_in_hr,
        "snow_in_hr": cp.snow_in_hr,
        "risk_level": cp.risk_level,
        "risk_reasons": cp.risk_reasons,
    }
