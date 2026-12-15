"""
Risk classification for truck routing based on weather and cargo weight.

This module implements the assessment rules for weather-based route recommendations.
These are project-specific rules for demonstration, not validated safety standards.
"""
from dataclasses import dataclass
from enum import Enum
from typing import List, Optional, Tuple


class RiskLevel(str, Enum):
    """Risk levels ordered from lowest to highest."""
    LOW = "Low"
    MODERATE = "Moderate"
    HIGH = "High"
    SEVERE = "Severe"
    NO_TRAVEL = "No Travel"
    
    @classmethod
    def ordering(cls) -> dict:
        """Return ordering for comparison."""
        return {
            cls.LOW: 0,
            cls.MODERATE: 1,
            cls.HIGH: 2,
            cls.SEVERE: 3,
            cls.NO_TRAVEL: 4,
        }
    
    def __lt__(self, other: 'RiskLevel') -> bool:
        return self.ordering()[self] < self.ordering()[other]
    
    def __le__(self, other: 'RiskLevel') -> bool:
        return self.ordering()[self] <= self.ordering()[other]


@dataclass
class WeatherData:
    """Weather conditions at a checkpoint."""
    wind_mph: Optional[float]  # None means data unavailable
    rain_in_hr: Optional[float]  # inches per hour
    snow_in_hr: Optional[float]  # inches per hour


@dataclass
class RiskAssessment:
    """Complete risk assessment for a checkpoint."""
    level: RiskLevel
    reasons: List[str]
    wind_risk: Optional[RiskLevel] = None
    rain_risk: Optional[RiskLevel] = None
    snow_risk: Optional[RiskLevel] = None


def classify_wind(wind_mph: Optional[float]) -> Tuple[RiskLevel, str]:
    """
    Classify wind speed into risk level.
    
    Rules:
    - < 25 mph: Low
    - 25-34 mph: Moderate
    - 35-44 mph: High
    - 45-54 mph: Severe
    - >= 55 mph: No Travel
    
    Boundary handling: Compare unrounded values. At shared boundaries,
    use the higher category (e.g., exactly 35 mph is High, not Moderate).
    """
    if wind_mph is None:
        return RiskLevel.LOW, "Wind data unavailable"
    
    if wind_mph < 25:
        return RiskLevel.LOW, f"Wind {wind_mph:.1f} mph is below 25 mph threshold"
    elif wind_mph < 35:
        return RiskLevel.MODERATE, f"Wind {wind_mph:.1f} mph is between 25-34 mph"
    elif wind_mph < 45:
        return RiskLevel.HIGH, f"Wind {wind_mph:.1f} mph is between 35-44 mph"
    elif wind_mph < 55:
        return RiskLevel.SEVERE, f"Wind {wind_mph:.1f} mph is between 45-54 mph"
    else:
        return RiskLevel.NO_TRAVEL, f"Wind {wind_mph:.1f} mph is at or above 55 mph"


def classify_rain(rain_in_hr: Optional[float]) -> Tuple[RiskLevel, str]:
    """
    Classify rain rate into risk level.
    
    Rules:
    - < 0.10 in/hr: Low
    - 0.10-0.25 in/hr: Moderate
    - 0.25-0.50 in/hr: High
    - 0.50-1.00 in/hr: Severe
    - > 1.00 in/hr: No Travel
    
    Boundary handling: At shared boundaries, use the higher category.
    Exactly 1.00 in/hr is Severe (No Travel requires strictly > 1.00).
    """
    if rain_in_hr is None:
        return RiskLevel.LOW, "Rain data unavailable"
    
    if rain_in_hr < 0.10:
        return RiskLevel.LOW, f"Rain {rain_in_hr:.2f} in/hr is below 0.10 in/hr threshold"
    elif rain_in_hr < 0.25:
        return RiskLevel.MODERATE, f"Rain {rain_in_hr:.2f} in/hr is between 0.10-0.25 in/hr"
    elif rain_in_hr < 0.50:
        return RiskLevel.HIGH, f"Rain {rain_in_hr:.2f} in/hr is between 0.25-0.50 in/hr"
    elif rain_in_hr <= 1.00:
        return RiskLevel.SEVERE, f"Rain {rain_in_hr:.2f} in/hr is between 0.50-1.00 in/hr"
    else:
        return RiskLevel.NO_TRAVEL, f"Rain {rain_in_hr:.2f} in/hr exceeds 1.00 in/hr"


def classify_snow(snow_in_hr: Optional[float]) -> Tuple[RiskLevel, str]:
    """
    Classify snowfall rate into risk level.
    
    Rules:
    - < 0.5 in/hr: Low
    - 0.5-1.0 in/hr: Moderate
    - 1.0-2.0 in/hr: High
    - 2.0-3.0 in/hr: Severe
    - > 3.0 in/hr: No Travel
    
    Boundary handling: At shared boundaries, use the higher category.
    Exactly 3.0 in/hr is Severe (No Travel requires strictly > 3.0).
    """
    if snow_in_hr is None:
        return RiskLevel.LOW, "Snow data unavailable"
    
    if snow_in_hr < 0.5:
        return RiskLevel.LOW, f"Snow {snow_in_hr:.1f} in/hr is below 0.5 in/hr threshold"
    elif snow_in_hr < 1.0:
        return RiskLevel.MODERATE, f"Snow {snow_in_hr:.1f} in/hr is between 0.5-1.0 in/hr"
    elif snow_in_hr < 2.0:
        return RiskLevel.HIGH, f"Snow {snow_in_hr:.1f} in/hr is between 1.0-2.0 in/hr"
    elif snow_in_hr <= 3.0:
        return RiskLevel.SEVERE, f"Snow {snow_in_hr:.1f} in/hr is between 2.0-3.0 in/hr"
    else:
        return RiskLevel.NO_TRAVEL, f"Snow {snow_in_hr:.1f} in/hr exceeds 3.0 in/hr"


def apply_load_rules(
    base_risk: RiskLevel,
    wind_mph: Optional[float],
    load_lb: float,
    reasons: List[str]
) -> Tuple[RiskLevel, List[str]]:
    """
    Apply cargo weight adjustments to wind-based risk.
    
    Load rules (only increase risk, never decrease):
    1. Wind >= 55 mph: No Travel for all loads
    2. Wind 45-54 mph with load > 30,000 lb: No Travel
    3. Wind 35-44 mph with load > 40,000 lb: at least Severe
    
    Returns the potentially upgraded risk level.
    """
    # Rule 1: Wind >= 55 mph is already No Travel from base classification
    
    # Rule 2: Wind 45-54 mph with load > 30,000 lb
    if wind_mph is not None and 45 <= wind_mph < 55:
        if load_lb > 30000:
            reasons.append(
                f"Wind {wind_mph:.1f} mph and load {load_lb:.0f} lb over 30,000 lb triggers No Travel"
            )
            return RiskLevel.NO_TRAVEL, reasons
    
    # Rule 3: Wind 35-44 mph with load > 40,000 lb -> at least Severe
    if wind_mph is not None and 35 <= wind_mph < 45:
        if load_lb > 40000:
            if base_risk < RiskLevel.SEVERE:
                reasons.append(
                    f"Wind {wind_mph:.1f} mph and load {load_lb:.0f} lb over 40,000 lb triggers Severe"
                )
                return RiskLevel.SEVERE, reasons
    
    return base_risk, reasons


def assess_checkpoint(
    weather: WeatherData,
    load_lb: float
) -> RiskAssessment:
    """
    Perform complete risk assessment for a checkpoint.
    
    Takes the highest applicable risk across wind, rain, snow, and load adjustments.
    Never reduces an existing risk level.
    """
    # Classify individual hazards
    wind_risk, wind_reason = classify_wind(weather.wind_mph)
    rain_risk, rain_reason = classify_rain(weather.rain_in_hr)
    snow_risk, snow_reason = classify_snow(weather.snow_in_hr)
    
    reasons = []
    
    # Find the highest base risk
    risks = [wind_risk, rain_risk, snow_risk]
    base_risk = max(risks, key=lambda r: RiskLevel.ordering()[r])
    
    # Add reasons for non-low risks
    if wind_risk != RiskLevel.LOW:
        reasons.append(wind_reason)
    if rain_risk != RiskLevel.LOW:
        reasons.append(rain_reason)
    if snow_risk != RiskLevel.LOW:
        reasons.append(snow_reason)
    
    # Apply load-based adjustments (may increase risk)
    final_risk, reasons = apply_load_rules(
        base_risk, weather.wind_mph, load_lb, reasons
    )
    
    return RiskAssessment(
        level=final_risk,
        reasons=reasons if reasons else ["All conditions below risk thresholds"],
        wind_risk=wind_risk,
        rain_risk=rain_risk,
        snow_risk=snow_risk,
    )


def get_risk_color(level: RiskLevel) -> str:
    """Return the hex color for a risk level."""
    colors = {
        RiskLevel.LOW: "#22C55E",       # Green
        RiskLevel.MODERATE: "#F59E0B",  # Amber
        RiskLevel.HIGH: "#F97316",      # Orange
        RiskLevel.SEVERE: "#EF4444",    # Red
        RiskLevel.NO_TRAVEL: "#7F1D1D", # Dark burgundy
    }
    return colors.get(level, "#6B7280")


def get_risk_weight(level: RiskLevel) -> int:
    """Return numeric weight for distance-weighted risk averaging."""
    weights = {
        RiskLevel.LOW: 0,
        RiskLevel.MODERATE: 1,
        RiskLevel.HIGH: 2,
        RiskLevel.SEVERE: 3,
        RiskLevel.NO_TRAVEL: 4,  # Should not be used in averages for eligible routes
    }
    return weights.get(level, 0)
