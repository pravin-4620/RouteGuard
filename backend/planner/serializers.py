from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from rest_framework import serializers


def valid_zone(value):
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError):
        raise serializers.ValidationError("Choose a valid time zone.")


class LocationInputSerializer(serializers.Serializer):
    timezone = serializers.CharField(required=False, validators=[valid_zone])
    """A confirmed location with coordinates and label."""
    label = serializers.CharField(max_length=255)
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lon = serializers.FloatField(min_value=-180, max_value=180)


class TripPlanRequestSerializer(serializers.Serializer):
    """Request to plan a trip with route alternatives."""

    origin = LocationInputSerializer()
    destination = LocationInputSerializer()
    departure_at = serializers.DateTimeField()
    departure_timezone = serializers.CharField(
        max_length=63, default="UTC", validators=[valid_zone]
    )
    load_lb = serializers.FloatField(min_value=0, max_value=100000, default=0)

    interval_miles = serializers.ChoiceField(choices=[10, 25, 50], default=25)

    def validate(self, data):
        """Validate origin and destination are distinct."""
        origin = data.get("origin")
        destination = data.get("destination")

        if origin and destination:
            # Check if coordinates are too close (within ~100 meters)
            lat_diff = abs(origin["lat"] - destination["lat"])
            lon_diff = abs(origin["lon"] - destination["lon"])

            if lat_diff < 0.001 and lon_diff < 0.001:
                raise serializers.ValidationError(
                    "Origin and destination must be different locations."
                )

        return data


class CheckpointSerializer(serializers.Serializer):
    """A checkpoint along the route with weather data."""

    lat = serializers.FloatField()
    lon = serializers.FloatField()
    mile = serializers.FloatField()
    eta = serializers.DateTimeField()
    eta_timezone = serializers.CharField()
    wind_mph = serializers.FloatField(allow_null=True)
    rain_in_hr = serializers.FloatField(allow_null=True)
    snow_in_hr = serializers.FloatField(allow_null=True)
    risk_level = serializers.CharField()
    risk_reasons = serializers.ListField(child=serializers.CharField())


class RouteSerializer(serializers.Serializer):
    """A route alternative with risk assessment."""

    id = serializers.CharField()
    label = serializers.CharField()
    distance_miles = serializers.FloatField()
    duration_hours = serializers.FloatField()
    arrival_at = serializers.DateTimeField()
    arrival_timezone = serializers.CharField()
    low_miles = serializers.FloatField()
    moderate_miles = serializers.FloatField()
    high_miles = serializers.FloatField()
    severe_miles = serializers.FloatField()
    no_travel_miles = serializers.FloatField()
    weighted_risk_avg = serializers.FloatField()
    is_eligible = serializers.BooleanField()
    eligibility_reason = serializers.CharField(allow_null=True)
    checkpoints = CheckpointSerializer(many=True)
    geometry = serializers.DictField()


class TripPlanResponseSerializer(serializers.Serializer):
    """Response with route alternatives and recommendation."""

    plan_id = serializers.CharField()
    data_source = serializers.CharField()
    forecast_issued_at = serializers.DateTimeField(allow_null=True)
    routes = RouteSerializer(many=True)
    recommended_route_id = serializers.CharField(allow_null=True)
    recommendation_reason = serializers.CharField(allow_null=True)
    warnings = serializers.ListField(child=serializers.CharField())


class LocationCandidateSerializer(serializers.Serializer):
    """A geocoding candidate for location search."""

    label = serializers.CharField()
    lat = serializers.FloatField()
    lon = serializers.FloatField()
    timezone = serializers.CharField(allow_null=True)
    country = serializers.CharField(allow_null=True)
    state = serializers.CharField(allow_null=True)


class LocationSearchResponseSerializer(serializers.Serializer):
    """Response for location autocomplete search."""

    candidates = LocationCandidateSerializer(many=True)


class ForecastPointSerializer(serializers.Serializer):
    """A forecast point for the heatmap."""

    lat = serializers.FloatField()
    lon = serializers.FloatField()


class HourlyForecastSerializer(serializers.Serializer):
    """Hourly forecast data for the corridor."""

    hour = serializers.IntegerField()
    timestamp = serializers.DateTimeField()
    points = serializers.ListField(child=serializers.DictField())


class RouteForecastResponseSerializer(serializers.Serializer):
    """Forecast data for the route corridor heatmap."""

    plan_id = serializers.CharField()
    reference_time = serializers.DateTimeField()
    available_hours = serializers.ListField(child=serializers.IntegerField())
    hourly_data = HourlyForecastSerializer(many=True)


class RerouteRequestSerializer(serializers.Serializer):
    origin = LocationInputSerializer()
    route = serializers.CharField(max_length=32)
    hazards = serializers.ListField(
        child=serializers.IntegerField(min_value=0), max_length=1200, default=list
    )
    interval_miles = serializers.ChoiceField(choices=[10, 25, 50], default=25)
