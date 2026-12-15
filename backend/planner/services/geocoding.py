"""Global city index for local use, optional Geoapify address lookup."""

import unicodedata
from functools import lru_cache

import geonamescache
import httpx
from django.conf import settings


def normalize(s):
    return "".join(
        c
        for c in unicodedata.normalize("NFKD", s.casefold())
        if not unicodedata.combining(c)
    )


@lru_cache(maxsize=1)
def cities():
    db = geonamescache.GeonamesCache()
    countries = db.get_countries()
    entries = []
    for c in sorted(db.get_cities().values(), key=lambda c: -c["population"]):
        country = countries[c["countrycode"]]["name"]
        name = c["name"]
        if name == "Bangalore":
            name = "Bengaluru"
        label = f"{name}, {country}"
        aliases = [name, c["name"], *c["alternatenames"]]
        if name == "Bengaluru":
            aliases.append("Bangalore")
        entries.append(
            (
                tuple(set(s.casefold() for s in aliases)),
                normalize(label),
                dict(
                    label=label,
                    lat=c["latitude"],
                    lon=c["longitude"],
                    country=country,
                    timezone=c["timezone"],
                ),
            )
        )
    return entries


def search_locations(query):
    if settings.GEOAPIFY_API_KEY:
        try:
            response = httpx.get(
                "https://api.geoapify.com/v1/geocode/autocomplete",
                params=dict(text=query, limit=6, apiKey=settings.GEOAPIFY_API_KEY),
                timeout=4,
            )
            response.raise_for_status()
            return [
                dict(
                    label=p["formatted"],
                    lat=p["lat"],
                    lon=p["lon"],
                    country=p.get("country"),
                    timezone=(p.get("timezone") or {}).get("name", "UTC"),
                )
                for p in (f["properties"] for f in response.json()["features"])
            ]
        except (httpx.HTTPError, ValueError, KeyError):
            pass
    q = normalize(query)
    matches = []
    for names, label, city in cities():
        if (
            label.startswith(q)
            or names
            and (q in names or any(a.startswith(q) for a in names))
        ):
            matches.append(
                (
                    0
                    if label.split(",")[0] == q
                    else 1
                    if q in names
                    else 2
                    if label.startswith(q)
                    else 3,
                    city,
                )
            )
    return [c for _, c in sorted(matches, key=lambda m: m[0])[:6]]
