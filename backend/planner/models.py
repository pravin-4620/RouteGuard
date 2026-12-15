from django.conf import settings
from django.db import models


class SavedTrip(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    name = models.CharField(max_length=150)
    inputs = models.JSONField()
    created = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name
