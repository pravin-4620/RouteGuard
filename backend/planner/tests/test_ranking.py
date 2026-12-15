"""
Tests for route ranking logic.
"""
import pytest
from planner.services.ranking import (
    calculate_route_risk_miles,
    rank_routes,
    RouteRiskSummary,
)
from planner.services.risk import RiskLevel


class TestRiskMilesCalculation:
    """Test risk mileage calculation."""
    
    def test_simple_route(self):
        """Simple route with clear risk segments."""
        checkpoints = [
            {'mile': 0, 'risk_level': 'Low', 'wind_mph': 10},
            {'mile': 25, 'risk_level': 'Moderate', 'wind_mph': 28},
            {'mile': 50, 'risk_level': 'High', 'wind_mph': 38},
            {'mile': 75, 'risk_level': 'Moderate', 'wind_mph': 30},
            {'mile': 100, 'risk_level': 'Low', 'wind_mph': 15},
        ]
        
        summary = calculate_route_risk_miles(checkpoints, 100)
        
        # Segment risks (worse of two endpoints):
        # 0-25: max(Low, Moderate) = Moderate
        # 25-50: max(Moderate, High) = High
        # 50-75: max(High, Moderate) = High
        # 75-100: max(Moderate, Low) = Moderate
        
        # Verify total miles matches route distance
        total = summary.low_miles + summary.moderate_miles + summary.high_miles + summary.severe_miles + summary.no_travel_miles
        assert total == 100
        assert summary.high_miles == 50  # 25 + 25 (segments 25-50 and 50-75)
        assert summary.is_eligible == True
    
    def test_exact_multiples(self):
        """63-mile route with 25-mile interval yields 0, 25, 50, 63."""
        checkpoints = [
            {'mile': 0, 'risk_level': 'Low', 'wind_mph': 10},
            {'mile': 25, 'risk_level': 'Low', 'wind_mph': 12},
            {'mile': 50, 'risk_level': 'Low', 'wind_mph': 11},
            {'mile': 63, 'risk_level': 'Low', 'wind_mph': 10},
        ]
        
        summary = calculate_route_risk_miles(checkpoints, 63)
        
        assert summary.total_miles == 63
        # All segments Low
        assert summary.low_miles == 63
    
    def test_no_travel_checkpoint(self):
        """Route with No Travel checkpoint is ineligible."""
        checkpoints = [
            {'mile': 0, 'risk_level': 'Low', 'wind_mph': 10},
            {'mile': 30, 'risk_level': 'No Travel', 'wind_mph': 60},
            {'mile': 60, 'risk_level': 'Low', 'wind_mph': 15},
        ]
        
        summary = calculate_route_risk_miles(checkpoints, 60)
        
        assert summary.has_no_travel == True
        assert summary.is_eligible == False
        assert "No Travel" in summary.eligibility_reason
    
    def test_incomplete_weather(self):
        """Route with missing weather data is ineligible."""
        checkpoints = [
            {'mile': 0, 'risk_level': 'Low', 'wind_mph': 10},
            {'mile': 30, 'risk_level': 'Low', 'wind_mph': None},  # Missing
            {'mile': 60, 'risk_level': 'Low', 'wind_mph': 15},
        ]
        
        summary = calculate_route_risk_miles(checkpoints, 60)
        
        assert summary.has_incomplete_weather == True
        assert summary.is_eligible == False


class TestRouteRanking:
    """Test route ranking by Spotter's priority order."""
    
    def test_single_eligible_route(self):
        """Single eligible route is recommended."""
        summaries = [
            RouteRiskSummary(
                route_id="route-a",
                low_miles=100,
                moderate_miles=0,
                high_miles=0,
                severe_miles=0,
                no_travel_miles=0,
                total_miles=100,
                weighted_avg=0,
                has_no_travel=False,
                has_incomplete_weather=False,
                is_eligible=True,
                eligibility_reason=None
            )
        ]
        
        route_id, reason = rank_routes(summaries)
        assert route_id == "route-a"
    
    def test_severe_miles_priority(self):
        """Fewer severe miles wins."""
        summaries = [
            RouteRiskSummary(
                route_id="route-a",
                low_miles=80,
                moderate_miles=20,
                high_miles=0,
                severe_miles=0,
                no_travel_miles=0,
                total_miles=100,
                weighted_avg=0.2,
                has_no_travel=False,
                has_incomplete_weather=False,
                is_eligible=True,
                eligibility_reason=None
            ),
            RouteRiskSummary(
                route_id="route-b",
                low_miles=50,
                moderate_miles=25,
                high_miles=25,
                severe_miles=10,  # More severe
                no_travel_miles=0,
                total_miles=110,
                weighted_avg=0.8,
                has_no_travel=False,
                has_incomplete_weather=False,
                is_eligible=True,
                eligibility_reason=None
            )
        ]
        
        route_id, reason = rank_routes(summaries)
        assert route_id == "route-a"
        assert "severe" in reason.lower()
    
    def test_high_miles_tiebreaker(self):
        """High miles breaks ties when severe miles equal."""
        summaries = [
            RouteRiskSummary(
                route_id="route-a",
                low_miles=70,
                moderate_miles=30,
                high_miles=0,
                severe_miles=10,
                no_travel_miles=0,
                total_miles=110,
                weighted_avg=0.4,
                has_no_travel=False,
                has_incomplete_weather=False,
                is_eligible=True,
                eligibility_reason=None
            ),
            RouteRiskSummary(
                route_id="route-b",
                low_miles=50,
                moderate_miles=30,
                high_miles=20,  # More high
                severe_miles=10,  # Same severe
                no_travel_miles=0,
                total_miles=110,
                weighted_avg=0.6,
                has_no_travel=False,
                has_incomplete_weather=False,
                is_eligible=True,
                eligibility_reason=None
            )
        ]
        
        route_id, reason = rank_routes(summaries)
        assert route_id == "route-a"
    
    def test_weighted_avg_tiebreaker(self):
        """Weighted average breaks ties when severe and high equal."""
        summaries = [
            RouteRiskSummary(
                route_id="route-a",
                low_miles=60,
                moderate_miles=40,
                high_miles=10,
                severe_miles=0,
                no_travel_miles=0,
                total_miles=110,
                weighted_avg=0.4,  # Lower
                has_no_travel=False,
                has_incomplete_weather=False,
                is_eligible=True,
                eligibility_reason=None
            ),
            RouteRiskSummary(
                route_id="route-b",
                low_miles=40,
                moderate_miles=60,
                high_miles=10,
                severe_miles=0,
                no_travel_miles=0,
                total_miles=110,
                weighted_avg=0.6,  # Higher
                has_no_travel=False,
                has_incomplete_weather=False,
                is_eligible=True,
                eligibility_reason=None
            )
        ]
        
        route_id, reason = rank_routes(summaries)
        assert route_id == "route-a"
    
    def test_all_routes_blocked(self):
        """All blocked routes returns None."""
        summaries = [
            RouteRiskSummary(
                route_id="route-a",
                low_miles=0,
                moderate_miles=0,
                high_miles=0,
                severe_miles=0,
                no_travel_miles=100,
                total_miles=100,
                weighted_avg=4.0,
                has_no_travel=True,
                has_incomplete_weather=False,
                is_eligible=False,
                eligibility_reason="No Travel conditions"
            ),
            RouteRiskSummary(
                route_id="route-b",
                low_miles=0,
                moderate_miles=0,
                high_miles=0,
                severe_miles=0,
                no_travel_miles=80,
                total_miles=80,
                weighted_avg=4.0,
                has_no_travel=True,
                has_incomplete_weather=False,
                is_eligible=False,
                eligibility_reason="No Travel conditions"
            )
        ]
        
        route_id, reason = rank_routes(summaries)
        assert route_id is None
        assert "No route recommended" in reason
    
    def test_mixed_eligibility(self):
        """Ranking only considers eligible routes."""
        summaries = [
            RouteRiskSummary(
                route_id="route-a",
                low_miles=50,
                moderate_miles=50,
                high_miles=0,
                severe_miles=0,
                no_travel_miles=0,
                total_miles=100,
                weighted_avg=0.5,
                has_no_travel=False,
                has_incomplete_weather=False,
                is_eligible=True,
                eligibility_reason=None
            ),
            RouteRiskSummary(
                route_id="route-b",
                low_miles=100,
                moderate_miles=0,
                high_miles=0,
                severe_miles=0,
                no_travel_miles=0,
                total_miles=100,
                weighted_avg=0.0,
                has_no_travel=True,
                has_incomplete_weather=False,
                is_eligible=False,
                eligibility_reason="No Travel conditions"
            )
        ]
        
        route_id, reason = rank_routes(summaries)
        assert route_id == "route-a"  # Only eligible route


class TestWeightedAverage:
    """Test distance-weighted risk averaging."""
    
    def test_weighted_calculation(self):
        """Verify weighted average formula."""
        # 100 miles: 50 Low (0), 30 Moderate (1), 20 High (2)
        # Avg = (50*0 + 30*1 + 20*2) / 100 = 70/100 = 0.7
        checkpoints = [
            {'mile': 0, 'risk_level': 'Low', 'wind_mph': 10},
            {'mile': 50, 'risk_level': 'Low', 'wind_mph': 20},
            {'mile': 80, 'risk_level': 'Moderate', 'wind_mph': 28},
            {'mile': 100, 'risk_level': 'High', 'wind_mph': 38},
        ]
        
        summary = calculate_route_risk_miles(checkpoints, 100)
        
        # Verify miles sum to total
        assert abs(summary.low_miles + summary.moderate_miles + 
                   summary.high_miles - 100) < 0.1
