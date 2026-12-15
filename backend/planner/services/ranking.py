"""
Route ranking based on weather risk and travel time.

Implements Spotter's exact priority order:
1. Severe miles (ascending)
2. High miles (ascending)
3. Weighted average risk (ascending)
4. Travel duration (ascending)
"""

from dataclasses import dataclass
from typing import List, Optional, Tuple

from .risk import RiskLevel


@dataclass
class RouteRiskSummary:
    """Risk summary for a route."""

    route_id: str
    low_miles: float
    moderate_miles: float
    high_miles: float
    severe_miles: float
    no_travel_miles: float
    total_miles: float
    weighted_avg: float
    has_no_travel: bool
    has_incomplete_weather: bool
    is_eligible: bool
    eligibility_reason: Optional[str]
    duration: float = 0


def _risk_level_value(level) -> int:
    """Get numeric ordering value for a risk level (string or enum)."""
    ordering = {
        "Low": 0,
        "Moderate": 1,
        "High": 2,
        "Severe": 3,
        "No Travel": 4,
        RiskLevel.LOW: 0,
        RiskLevel.MODERATE: 1,
        RiskLevel.HIGH: 2,
        RiskLevel.SEVERE: 3,
        RiskLevel.NO_TRAVEL: 4,
    }
    return ordering.get(level, 0)


def calculate_route_risk_miles(
    checkpoints: List[dict], total_distance: float
) -> RouteRiskSummary:
    """
    Calculate risk miles for a route from checkpoints.

    Each segment between consecutive checkpoints is assigned
    the worse of the two endpoint risks.

    Args:
        checkpoints: List of checkpoint dicts with 'mile' and 'risk_level'
        total_distance: Total route distance in miles

    Returns:
        RouteRiskSummary with mile breakdown
    """
    if len(checkpoints) < 2:
        return RouteRiskSummary(
            route_id="",
            low_miles=0,
            moderate_miles=0,
            high_miles=0,
            severe_miles=0,
            no_travel_miles=0,
            total_miles=total_distance,
            weighted_avg=0,
            has_no_travel=False,
            has_incomplete_weather=False,
            is_eligible=False,
            eligibility_reason="Insufficient checkpoint data",
        )

    # Sort checkpoints by mile
    sorted_checkpoints = sorted(checkpoints, key=lambda c: c.get("mile", 0))

    # Track miles by risk level (using strings as keys for simplicity)
    risk_miles = {
        "Low": 0.0,
        "Moderate": 0.0,
        "High": 0.0,
        "Severe": 0.0,
        "No Travel": 0.0,
    }

    has_no_travel = False
    has_incomplete_weather = False

    # Process segments
    for i in range(len(sorted_checkpoints) - 1):
        cp1 = sorted_checkpoints[i]
        cp2 = sorted_checkpoints[i + 1]

        segment_distance = cp2["mile"] - cp1["mile"]

        # Get risk levels as strings
        risk1 = cp1.get("risk_level", "Low")
        risk2 = cp2.get("risk_level", "Low")

        # Convert RiskLevel enum to string if needed
        if isinstance(risk1, RiskLevel):
            risk1 = risk1.value
        if isinstance(risk2, RiskLevel):
            risk2 = risk2.value

        # Check for incomplete weather
        if any(
            c.get("wind_mph") is None
            or c.get("rain_in_hr", 0) is None
            or c.get("snow_in_hr", 0) is None
            or c.get("risk_level") == "Unknown"
            for c in (cp1, cp2)
        ):
            has_incomplete_weather = True
            continue

        # Take the worse risk by comparing numeric values
        worse_risk = (
            risk1 if _risk_level_value(risk1) >= _risk_level_value(risk2) else risk2
        )

        if worse_risk == "No Travel":
            has_no_travel = True

        risk_miles[worse_risk] += segment_distance

    # Calculate weighted average
    total_classified = sum(risk_miles.values())
    if total_classified > 0:
        weighted_sum = sum(
            _risk_level_value(level) * miles for level, miles in risk_miles.items()
        )
        weighted_avg = weighted_sum / total_classified
    else:
        weighted_avg = 0.0

    # Check eligibility
    is_eligible = True
    eligibility_reason = None

    if has_no_travel:
        is_eligible = False
        eligibility_reason = "Route contains No Travel weather conditions"
    elif has_incomplete_weather:
        is_eligible = False
        eligibility_reason = "Weather data unavailable for some checkpoints"

    return RouteRiskSummary(
        route_id="",
        low_miles=risk_miles["Low"],
        moderate_miles=risk_miles["Moderate"],
        high_miles=risk_miles["High"],
        severe_miles=risk_miles["Severe"],
        no_travel_miles=risk_miles["No Travel"],
        total_miles=total_distance,
        weighted_avg=weighted_avg,
        has_no_travel=has_no_travel,
        has_incomplete_weather=has_incomplete_weather,
        is_eligible=is_eligible,
        eligibility_reason=eligibility_reason,
    )


def rank_routes(
    route_summaries: List[RouteRiskSummary],
) -> Tuple[Optional[str], Optional[str]]:
    """
    Rank routes according to Spotter's priority order.

    Sorts by (Severe miles, High miles, weighted avg, duration).

    Args:
        route_summaries: List of route risk summaries

    Returns:
        Tuple of (recommended_route_id, recommendation_reason)
    """
    if not route_summaries:
        return None, "No routes available"

    # Filter to eligible routes
    eligible = [r for r in route_summaries if r.is_eligible]

    if not eligible:
        return (
            None,
            "No route recommended for this departure - all routes have restrictions",
        )

    if len(eligible) == 1:
        return eligible[0].route_id, "Only one eligible route available"

    winner, runner = sorted(
        eligible,
        key=lambda r: (
            r.severe_miles,
            r.high_miles,
            r.weighted_avg,
            r.duration,
            r.route_id,
        ),
    )[:2]
    if winner.severe_miles < runner.severe_miles:
        reason = "Fewest severe-weather miles"
    elif winner.high_miles < runner.high_miles:
        reason = "Fewer high-risk miles at the same severe exposure"
    elif winner.weighted_avg < runner.weighted_avg:
        reason = "Lower average weather risk"
    elif winner.duration < runner.duration:
        reason = "Fastest among equally rated routes"
    else:
        reason = "Equal weather risk and travel time"
    return winner.route_id, reason
