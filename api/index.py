"""Vercel Python entry point. Expose only the Django WSGI app."""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.hosted")

from django.core.wsgi import get_wsgi_application

app = get_wsgi_application()
