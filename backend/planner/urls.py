from django.urls import path

from . import accounts, views

urlpatterns = [
    path("routes/<str:plan_id>/reroute/", views.reroute),
    path("routes/<str:plan_id>/watch/", views.watch),
    path("account/", accounts.account),
    path("trips/", accounts.trips),
    path("trips/<int:pk>/", accounts.trips),
    path("locations/", views.location_search, name="location-search"),
    path("routes/plan/", views.plan_routes, name="plan-routes"),
    path("routes/<str:plan_id>/forecast/", views.route_forecast, name="route-forecast"),
]
