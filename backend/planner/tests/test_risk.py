"""
Tests for risk classification and ranking logic.
"""
import pytest
from planner.services.risk import (
    RiskLevel,
    classify_wind,
    classify_rain,
    classify_snow,
    apply_load_rules,
    assess_checkpoint,
    WeatherData,
)


class TestWindClassification:
    """Test wind speed risk classification."""
    
    def test_low_wind(self):
        """Wind below 25 mph is Low."""
        level, reason = classify_wind(10.0)
        assert level == RiskLevel.LOW
        
        level, reason = classify_wind(24.9)
        assert level == RiskLevel.LOW
    
    def test_moderate_wind(self):
        """Wind 25-34 mph is Moderate."""
        level, reason = classify_wind(25.0)
        assert level == RiskLevel.MODERATE
        
        level, reason = classify_wind(30.0)
        assert level == RiskLevel.MODERATE
        
        level, reason = classify_wind(34.9)
        assert level == RiskLevel.MODERATE
    
    def test_high_wind(self):
        """Wind 35-44 mph is High."""
        level, reason = classify_wind(35.0)
        assert level == RiskLevel.HIGH
        
        level, reason = classify_wind(40.0)
        assert level == RiskLevel.HIGH
        
        level, reason = classify_wind(44.9)
        assert level == RiskLevel.HIGH
    
    def test_severe_wind(self):
        """Wind 45-54 mph is Severe."""
        level, reason = classify_wind(45.0)
        assert level == RiskLevel.SEVERE
        
        level, reason = classify_wind(50.0)
        assert level == RiskLevel.SEVERE
        
        level, reason = classify_wind(54.9)
        assert level == RiskLevel.SEVERE
    
    def test_no_travel_wind(self):
        """Wind >= 55 mph is No Travel."""
        level, reason = classify_wind(55.0)
        assert level == RiskLevel.NO_TRAVEL
        
        level, reason = classify_wind(60.0)
        assert level == RiskLevel.NO_TRAVEL
    
    def test_decimal_below_boundary(self):
        """Decimal values immediately below boundaries."""
        level, reason = classify_wind(24.99)
        assert level == RiskLevel.LOW
        
        level, reason = classify_wind(34.99)
        assert level == RiskLevel.MODERATE
        
        level, reason = classify_wind(44.99)
        assert level == RiskLevel.HIGH
        
        level, reason = classify_wind(54.99)
        assert level == RiskLevel.SEVERE
    
    def test_null_wind(self):
        """Null wind returns Low with reason."""
        level, reason = classify_wind(None)
        assert level == RiskLevel.LOW
        assert "unavailable" in reason.lower()


class TestRainClassification:
    """Test rain rate risk classification."""
    
    def test_low_rain(self):
        """Rain < 0.10 in/hr is Low."""
        level, reason = classify_rain(0.05)
        assert level == RiskLevel.LOW
        
        level, reason = classify_rain(0.099)
        assert level == RiskLevel.LOW
    
    def test_moderate_rain(self):
        """Rain 0.10-0.25 in/hr is Moderate."""
        level, reason = classify_rain(0.10)
        assert level == RiskLevel.MODERATE
        
        level, reason = classify_rain(0.20)
        assert level == RiskLevel.MODERATE
    
    def test_high_rain(self):
        """Rain 0.25-0.50 in/hr is High."""
        level, reason = classify_rain(0.25)
        assert level == RiskLevel.HIGH
        
        level, reason = classify_rain(0.40)
        assert level == RiskLevel.HIGH
    
    def test_severe_rain(self):
        """Rain 0.50-1.00 in/hr is Severe."""
        level, reason = classify_rain(0.50)
        assert level == RiskLevel.SEVERE
        
        level, reason = classify_rain(1.00)
        assert level == RiskLevel.SEVERE  # Boundary stays Severe
    
    def test_no_travel_rain(self):
        """Rain > 1.00 in/hr is No Travel."""
        level, reason = classify_rain(1.01)
        assert level == RiskLevel.NO_TRAVEL
        
        level, reason = classify_rain(2.0)
        assert level == RiskLevel.NO_TRAVEL


class TestSnowClassification:
    """Test snowfall rate risk classification."""
    
    def test_low_snow(self):
        """Snow < 0.5 in/hr is Low."""
        level, reason = classify_snow(0.3)
        assert level == RiskLevel.LOW
        
        level, reason = classify_snow(0.49)
        assert level == RiskLevel.LOW
    
    def test_moderate_snow(self):
        """Snow 0.5-1.0 in/hr is Moderate."""
        level, reason = classify_snow(0.5)
        assert level == RiskLevel.MODERATE
        
        level, reason = classify_snow(0.8)
        assert level == RiskLevel.MODERATE
    
    def test_high_snow(self):
        """Snow 1.0-2.0 in/hr is High."""
        level, reason = classify_snow(1.0)
        assert level == RiskLevel.HIGH
        
        level, reason = classify_snow(1.5)
        assert level == RiskLevel.HIGH
    
    def test_severe_snow(self):
        """Snow 2.0-3.0 in/hr is Severe."""
        level, reason = classify_snow(2.0)
        assert level == RiskLevel.SEVERE
        
        level, reason = classify_snow(3.0)
        assert level == RiskLevel.SEVERE  # Boundary stays Severe
    
    def test_no_travel_snow(self):
        """Snow > 3.0 in/hr is No Travel."""
        level, reason = classify_snow(3.1)
        assert level == RiskLevel.NO_TRAVEL
        
        level, reason = classify_snow(5.0)
        assert level == RiskLevel.NO_TRAVEL


class TestLoadRules:
    """Test cargo weight adjustments to wind risk."""
    
    def test_wind_55_plus_all_loads(self):
        """Wind >= 55 mph is No Travel for all loads."""
        # Base risk is already No Travel
        risk, reasons = apply_load_rules(
            RiskLevel.NO_TRAVEL, 55.0, 0, []
        )
        assert risk == RiskLevel.NO_TRAVEL
        
        risk, reasons = apply_load_rules(
            RiskLevel.NO_TRAVEL, 60.0, 50000, []
        )
        assert risk == RiskLevel.NO_TRAVEL
    
    def test_wind_45_54_over_30k(self):
        """Wind 45-54 mph with load > 30,000 lb is No Travel."""
        risk, reasons = apply_load_rules(
            RiskLevel.SEVERE, 45.0, 30001, []
        )
        assert risk == RiskLevel.NO_TRAVEL
        assert "30,000 lb" in reasons[0]
        
        risk, reasons = apply_load_rules(
            RiskLevel.SEVERE, 50.0, 40000, []
        )
        assert risk == RiskLevel.NO_TRAVEL
    
    def test_wind_45_54_at_or_below_30k(self):
        """Wind 45-54 mph with load <= 30,000 lb stays Severe."""
        risk, reasons = apply_load_rules(
            RiskLevel.SEVERE, 45.0, 30000, []
        )
        assert risk == RiskLevel.SEVERE
        
        risk, reasons = apply_load_rules(
            RiskLevel.SEVERE, 50.0, 25000, []
        )
        assert risk == RiskLevel.SEVERE
    
    def test_wind_35_44_over_40k(self):
        """Wind 35-44 mph with load > 40,000 lb is Severe."""
        # Even if base was High
        risk, reasons = apply_load_rules(
            RiskLevel.HIGH, 35.0, 40001, []
        )
        assert risk == RiskLevel.SEVERE
        assert "40,000 lb" in reasons[0]
        
        risk, reasons = apply_load_rules(
            RiskLevel.HIGH, 40.0, 45000, []
        )
        assert risk == RiskLevel.SEVERE
    
    def test_wind_35_44_at_or_below_40k(self):
        """Wind 35-44 mph with load <= 40,000 lb stays at base risk."""
        risk, reasons = apply_load_rules(
            RiskLevel.HIGH, 35.0, 40000, []
        )
        assert risk == RiskLevel.HIGH
        
        risk, reasons = apply_load_rules(
            RiskLevel.HIGH, 40.0, 35000, []
        )
        assert risk == RiskLevel.HIGH
    
    def test_load_never_reduces_risk(self):
        """Load rules never reduce existing risk level."""
        # Already Severe from rain, wind is Moderate
        risk, reasons = apply_load_rules(
            RiskLevel.SEVERE, 20.0, 50000, ["Rain is Severe"]
        )
        assert risk == RiskLevel.SEVERE


class TestFullAssessment:
    """Test complete checkpoint risk assessment."""
    
    def test_all_low_conditions(self):
        """All conditions below thresholds = Low."""
        weather = WeatherData(
            wind_mph=10.0,
            rain_in_hr=0.05,
            snow_in_hr=0.1
        )
        assessment = assess_checkpoint(weather, 25000)
        assert assessment.level == RiskLevel.LOW
    
    def test_highest_risk_wins(self):
        """Highest risk from any hazard wins."""
        weather = WeatherData(
            wind_mph=30.0,  # Moderate
            rain_in_hr=0.40,  # High
            snow_in_hr=0.0  # Low
        )
        assessment = assess_checkpoint(weather, 25000)
        assert assessment.level == RiskLevel.HIGH
        assert any("rain" in r.lower() for r in assessment.reasons)
    
    def test_load_upgrade_with_wind(self):
        """Load can upgrade wind-based risk."""
        weather = WeatherData(
            wind_mph=46.0,  # Severe base
            rain_in_hr=0.0,
            snow_in_hr=0.0
        )
        assessment = assess_checkpoint(weather, 35000)  # > 30k
        assert assessment.level == RiskLevel.NO_TRAVEL
    
    def test_missing_weather_data(self):
        """Missing weather data doesn't create false risk."""
        weather = WeatherData(
            wind_mph=None,
            rain_in_hr=None,
            snow_in_hr=None
        )
        assessment = assess_checkpoint(weather, 30000)
        assert assessment.level == RiskLevel.LOW  # Unknown = assume safe
        # Should have reasons about data being unavailable or thresholds
        assert len(assessment.reasons) > 0
    
    def test_competing_hazards(self):
        """Multiple hazards all contribute to reasons."""
        weather = WeatherData(
            wind_mph=38.0,  # High
            rain_in_hr=0.30,  # High
            snow_in_hr=1.5  # High
        )
        assessment = assess_checkpoint(weather, 25000)
        assert assessment.level == RiskLevel.HIGH
        assert len(assessment.reasons) >= 3


class TestRiskLevelOrdering:
    """Test RiskLevel comparison operators."""
    
    def test_ordering(self):
        """Risk levels compare correctly."""
        assert RiskLevel.LOW < RiskLevel.MODERATE
        assert RiskLevel.MODERATE < RiskLevel.HIGH
        assert RiskLevel.HIGH < RiskLevel.SEVERE
        assert RiskLevel.SEVERE < RiskLevel.NO_TRAVEL
    
    def test_max_function(self):
        """max() works with RiskLevel."""
        highest = max(RiskLevel.LOW, RiskLevel.SEVERE, RiskLevel.MODERATE)
        assert highest == RiskLevel.SEVERE
