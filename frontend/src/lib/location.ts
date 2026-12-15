import timezoneAt from "@photostructure/tz-lookup";
import type { Location } from "../api/client";
export function deviceOrigin([lon, lat]: [number, number]): Location {
  return {
    label: "Current location",
    lat,
    lon,
    timezone: timezoneAt(lat, lon),
  };
}
export function locateDevice(): Promise<Location> {
  return new Promise((resolve, reject) => {
    if (!navigator.geolocation)
      return reject(
        Error(
          "Location requires HTTPS or localhost. Choose a city or drop a pin.",
        ),
      );
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        const place = deviceOrigin([coords.longitude, coords.latitude]);
        if (coords.accuracy > 75) {
          place.label = "Approximate location";
          place.accuracy = Math.round(coords.accuracy);
        }
        resolve(place);
      },
      (error) =>
        reject(
          Error(
            error.code === 1
              ? "Location blocked. Allow access in browser settings or drop a pin."
              : "Could not get a GPS fix. Retry or select a city.",
          ),
        ),
      { enableHighAccuracy: true, maximumAge: 5000, timeout: 12000 },
    );
  });
}
