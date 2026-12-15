from django.contrib import admin

from .models import SavedTrip

admin.site.site_header = "RouteGuard operations"


@admin.register(SavedTrip)
class Trips(admin.ModelAdmin):
    list_display = ("name", "owner", "created")
    search_fields = ("name", "owner__username")
    list_filter = ("created",)
    readonly_fields = ("inputs",)
