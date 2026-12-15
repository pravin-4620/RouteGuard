from django.contrib.auth import login, logout
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.shortcuts import get_object_or_404
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from .models import SavedTrip
from .serializers import TripPlanRequestSerializer


@ensure_csrf_cookie
@csrf_protect
@api_view(["GET", "POST"])
@permission_classes([AllowAny])
def account(request):
    if request.method == "POST":
        action = request.data.get("action")
        if action == "logout":
            logout(request)
        elif action in ("login", "signup"):
            form = (
                UserCreationForm(data=request.data)
                if action == "signup"
                else AuthenticationForm(request, data=request.data)
            )
            if not form.is_valid():
                return Response(
                    {"error": next(iter(form.errors.values()))[0]}, status=400
                )
            login(request, form.save() if action == "signup" else form.get_user())
        else:
            return Response({"error": "Invalid action"}, status=400)
    return Response(
        dict(username=request.user.get_username(), staff=request.user.is_staff)
    )


@api_view(["GET", "POST", "PATCH", "DELETE"])
@permission_classes([IsAuthenticated])
def trips(request, pk=None):
    qs = SavedTrip.objects.filter(owner=request.user)
    if request.method == "GET":
        return Response(
            list(qs.order_by("-created").values("id", "name", "inputs", "created"))
        )
    if pk is not None and request.method in ("PATCH", "DELETE"):
        trip = get_object_or_404(qs, pk=pk)
        if request.method == "DELETE":
            trip.delete()
            return Response({"ok": True})
    elif request.method == "POST" and pk is None:
        serializer = TripPlanRequestSerializer(data=request.data.get("inputs", {}))
        serializer.is_valid(raise_exception=True)
        trip = SavedTrip(owner=request.user, inputs=serializer.data)
    else:
        return Response(status=405)
    name = str(request.data.get("name", "")).strip()
    if not 0 < len(name) <= 150:
        return Response({"error": "Enter a name up to 150 characters."}, status=400)
    trip.name = name
    trip.save()
    return Response({"id": trip.pk})
