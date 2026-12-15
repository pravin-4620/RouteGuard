"""
Tests for checkpoint generation.
"""
import pytest
from planner.services.checkpoints import (
    haversine_distance,
    Coordinate,
    interpolate_checkpoints,
)


class TestHaversineDistance:
    """Test distance calculations."""
    
    def test_same_point(self):
        """Distance to same point is zero."""
        coord = Coordinate(lat=40.0, lon=-74.0)
        distance = haversine_distance(coord, coord)
        assert distance < 0.01
    
    def test_known_distance(self):
        """Test known distance between cities."""
        # Chicago to New York is approximately 700-800 miles
        chicago = Coordinate(lat=41.8781, lon=-87.6298)
        new_york = Coordinate(lat=40.7128, lon=-74.0060)
        
        distance = haversine_distance(chicago, new_york)
        assert 700 < distance < 800
    
    def test_latitude_only(self):
        """Distance along same longitude."""
        coord1 = Coordinate(lat=40.0, lon=-74.0)
        coord2 = Coordinate(lat=41.0, lon=-74.0)
        
        distance = haversine_distance(coord1, coord2)
        # 1 degree latitude is about 69 miles
        assert 68 < distance < 70


class TestCheckpointInterpolation:
    """Test checkpoint generation."""
    
    def test_10_mile_interval(self):
        """10-mile interval generates correct checkpoints."""
        # 50-mile straight line
        geometry = [
            Coordinate(lat=40.0, lon=-74.0),
            Coordinate(lat=40.7, lon=-74.0),  # ~49 miles north
        ]
        
        checkpoints = interpolate_checkpoints(geometry, interval_miles=10)
        
        # Should have 0, 10, 20, 30, 40, ~49 miles
        assert len(checkpoints) == 6
        assert checkpoints[0].mile == 0
        assert checkpoints[-1].mile == pytest.approx(49, rel=0.1)
    
    def test_25_mile_interval(self):
        """25-mile interval with 63-mile route."""
        # Simulate 63-mile route
        geometry = [
            Coordinate(lat=40.0, lon=-74.0),
            Coordinate(lat=40.9, lon=-74.0),  # ~62 miles
        ]
        
        checkpoints = interpolate_checkpoints(geometry, interval_miles=25)
        
        # Should have 0, 25, 50, ~62 miles
        miles = [cp.mile for cp in checkpoints]
        assert 0 in miles
        assert any(abs(m - 25) < 1 for m in miles)
        assert any(abs(m - 50) < 1 for m in miles)
        # Destination included
        assert checkpoints[-1].mile == pytest.approx(62, rel=0.1)
    
    def test_50_mile_interval(self):
        """50-mile interval."""
        geometry = [
            Coordinate(lat=40.0, lon=-74.0),
            Coordinate(lat=42.0, lon=-74.0),  # ~138 miles
        ]
        
        checkpoints = interpolate_checkpoints(geometry, interval_miles=50)
        
        # 0, 50, 100, ~138
        assert len(checkpoints) == 4
    
    def test_destination_included(self):
        """Destination is always included, never duplicated."""
        # Exactly 100 miles
        geometry = [
            Coordinate(lat=40.0, lon=-74.0),
            Coordinate(lat=41.45, lon=-74.0),  # ~100 miles
        ]
        
        checkpoints = interpolate_checkpoints(geometry, interval_miles=25)
        
        # 0, 25, 50, 75, 100
        miles = [cp.mile for cp in checkpoints]
        assert miles[-1] == pytest.approx(100, rel=0.1)
        # No duplicate at 100
        assert sum(1 for m in miles if abs(m - 100) < 0.1) == 1
    
    def test_short_route(self):
        """Route shorter than interval still has origin and destination."""
        geometry = [
            Coordinate(lat=40.0, lon=-74.0),
            Coordinate(lat=40.1, lon=-74.0),  # ~7 miles
        ]
        
        checkpoints = interpolate_checkpoints(geometry, interval_miles=25)
        
        # Just origin and destination
        assert len(checkpoints) == 2
        assert checkpoints[0].mile == 0
        assert checkpoints[-1].mile == pytest.approx(7, rel=0.1)
    
    def test_empty_geometry(self):
        """Empty geometry returns empty checkpoints."""
        checkpoints = interpolate_checkpoints([], interval_miles=25)
        assert checkpoints == []
    
    def test_single_point(self):
        """Single point returns empty (no route)."""
        geometry = [Coordinate(lat=40.0, lon=-74.0)]
        checkpoints = interpolate_checkpoints(geometry, interval_miles=25)
        assert checkpoints == []
