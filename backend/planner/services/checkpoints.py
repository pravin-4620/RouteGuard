"""
Checkpoint generation along routes.

Interpolates checkpoints at specified intervals along the road geometry,
including the origin and exact destination.
"""

import math
from dataclasses import dataclass
from typing import List


@dataclass
class Checkpoint:
    """A checkpoint along the route."""

    lat: float
    lon: float
    mile: float
    # ETA will be computed separately


@dataclass
class Coordinate:
    """A geographic coordinate."""

    lat: float
    lon: float


def haversine_distance(coord1: Coordinate, coord2: Coordinate) -> float:
    """
    Calculate the great-circle distance between two points in miles.
    Uses the haversine formula.
    """
    R = 3958.8  # Earth's radius in miles

    lat1, lon1 = math.radians(coord1.lat), math.radians(coord1.lon)
    lat2, lon2 = math.radians(coord2.lat), math.radians(coord2.lon)

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    return R * c


def interpolate_checkpoints(
    geometry: List[Coordinate], interval_miles: float, include_destination: bool = True
) -> List[Checkpoint]:
    """
    Generate checkpoints at specified intervals along the geometry.

    Args:
        geometry: List of coordinates forming the route
        interval_miles: Distance between checkpoints (10, 25, or 50 miles)
        include_destination: Always include the exact destination

    Returns:
        List of checkpoints with mile positions
    """
    if len(geometry) < 2:
        return []

    checkpoints = []
    cumulative_distance = 0.0
    next_checkpoint_mile = 0.0

    # Always start with origin at mile 0
    checkpoints.append(Checkpoint(lat=geometry[0].lat, lon=geometry[0].lon, mile=0.0))
    next_checkpoint_mile = interval_miles

    # Walk through geometry segments
    for i in range(len(geometry) - 1):
        start = geometry[i]
        end = geometry[i + 1]
        segment_distance = haversine_distance(start, end)

        # Check if we need to add checkpoints within this segment
        while next_checkpoint_mile <= cumulative_distance + segment_distance:
            # Interpolate position
            fraction = (next_checkpoint_mile - cumulative_distance) / segment_distance
            fraction = max(0.0, min(1.0, fraction))

            lat = start.lat + fraction * (end.lat - start.lat)
            lon = start.lon + fraction * (end.lon - start.lon)

            checkpoints.append(Checkpoint(lat=lat, lon=lon, mile=next_checkpoint_mile))

            next_checkpoint_mile += interval_miles

        cumulative_distance += segment_distance

    # Add destination if not already included (or very close)
    if include_destination and geometry:
        dest = geometry[-1]
        total_distance = cumulative_distance

        # Check if last checkpoint is within 0.1 miles of destination
        if not checkpoints or abs(checkpoints[-1].mile - total_distance) > 0.1:
            checkpoints.append(
                Checkpoint(lat=dest.lat, lon=dest.lon, mile=round(total_distance, 2))
            )

    return checkpoints


def generate_checkpoints_with_etas(
    geometry: List[Coordinate], segment_times: List[float], interval_miles: float
) -> List[dict]:
    """
    Generate checkpoints with ETAs based on segment travel times.

    Args:
        geometry: Route coordinates
        segment_times: Travel time in seconds for each segment
        interval_miles: Checkpoint interval

    Returns:
        List of checkpoint dicts with mile position and cumulative time
    """
    if len(geometry) < 2:
        return []

    checkpoints = []
    cumulative_distance = 0.0
    cumulative_time = 0.0
    next_checkpoint_mile = 0.0

    # Origin checkpoint
    checkpoints.append(
        {
            "lat": geometry[0].lat,
            "lon": geometry[0].lon,
            "mile": 0.0,
            "cumulative_time_seconds": 0.0,
        }
    )
    next_checkpoint_mile = interval_miles

    # Process each segment
    for i in range(len(geometry) - 1):
        start = geometry[i]
        end = geometry[i + 1]
        segment_distance = haversine_distance(start, end)
        segment_time = segment_times[i] if i < len(segment_times) else 0.0

        # Check for checkpoints within this segment
        while next_checkpoint_mile <= cumulative_distance + segment_distance:
            fraction = (next_checkpoint_mile - cumulative_distance) / segment_distance
            fraction = max(0.0, min(1.0, fraction))

            lat = start.lat + fraction * (end.lat - start.lat)
            lon = start.lon + fraction * (end.lon - start.lon)

            # Interpolate time within segment
            interp_time = cumulative_time + fraction * segment_time

            checkpoints.append(
                {
                    "lat": lat,
                    "lon": lon,
                    "mile": next_checkpoint_mile,
                    "cumulative_time_seconds": interp_time,
                }
            )

            next_checkpoint_mile += interval_miles

        cumulative_distance += segment_distance
        cumulative_time += segment_time

    # Add destination
    dest = geometry[-1]
    total_distance = cumulative_distance

    if not checkpoints or abs(checkpoints[-1]["mile"] - total_distance) > 1e-7:
        checkpoints.append(
            {
                "lat": dest.lat,
                "lon": dest.lon,
                "mile": total_distance,
                "cumulative_time_seconds": cumulative_time,
            }
        )

    return checkpoints
