# RouteGuard

Compare weather along truck routes using React, MapLibre GL, Django REST Framework and Open-Meteo. Create an account or log in before planning a trip. Accounts can save, reopen, rename and delete their own trip inputs.

![RouteGuard comparing three truck routes with forecast risk and arrival times](docs/route-comparison.png)

## Local setup

Use Python 3.11+ and a current Node.js LTS release. From the project root in one terminal run

```sh
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

From the project root in a second terminal run

```sh
cd frontend
npm ci
npm run dev
```

Open [RouteGuard](http://localhost:5173). Vite proxies /api/, /admin/ and admin static assets to Django on port 8000. For staff access, run `venv/bin/python manage.py createsuperuser` in backend and open [Django admin](http://localhost:5173/admin/). Public registration only creates regular users. Sessions use Django cookies. Local SQLite stores accounts and saved inputs. Unit preferences stay on this device.

## Account access

On first visit, select **Create an account**. Enter a username and confirm your password. Registration signs you in automatically. Log out from the account menu. Django requires a session for place searches, planning, forecasts, monitoring, rerouting and saved trips. Account access and the health check remain available before login. Only the owner can retrieve a live plan. Plans created before this change must be recalculated. Staff accounts use the separate Django admin login.

## Try the planner

- **Compare routes** requests live truck roads and weather. Try London to Manchester. The service requests three candidates and displays the distinct ones returned. Some trips have fewer options or exceed public server limits. On Valhalla distance error 154, RouteGuard tries up to four truck legs via nearby GeoNames cities. These automatic stops can add detours and exclude dwell time. Only legs meeting within five meters are joined. If no connected itinerary is available, plan shorter sections manually.
- The test-only fixture in backend/planner/tests/fixtures/chennai.json contains Valhalla geometry and timing derived from [OpenStreetMap](https://www.openstreetmap.org/copyright), licensed under ODbL.
- Search cities or use the pin buttons to set endpoints. Check the departure time zone, particularly near borders. Reopening a saved trip refreshes departure to one hour ahead. Verify the time before recalculating.
- Choose a route and click a checkpoint for its forecast at arrival. Scrub the timeline to see relative weather intensity across the corridor at a common hour after departure. Each forecast hour fades into the next. Color represents the risk level. Low-risk areas grow more visible as wind, rain or snow approaches Moderate. Moving the slider switches the dots and checkpoint values to the selected hour. Select Show ETAs to restore arrival forecasts. The route ranking uses checkpoint observations and stays fixed when scrubbing.

## Data sources and limits

- The default local setup uses [Valhalla's public demo server](https://github.com/valhalla/valhalla#demo-server) with truck costing, a one-request-per-second guard and an hour of route caching. Use a dedicated VALHALLA_URL or an appropriate hosted service before publishing. Follow provider usage, identification and attribution requirements. Never load test public providers.
- [GeoNames](https://www.geonames.org/) city data via geonamescache (CC BY 4.0) supports international offline lookup. Small places and individual addresses may require pins. Set GEOAPIFY_API_KEY in backend/.env to switch to [Geoapify](https://www.geoapify.com/) address search and truck routing. Its balanced, short and fewer-maneuver preferences can return the same path. Retain Geoapify attribution when using it.
- Map tiles come from [OpenFreeMap](https://openfreemap.org/) and OpenMapTiles using OpenStreetMap data. MapLibre renders the map and weather layers.
- [Open-Meteo](https://open-meteo.com/) hourly wind, rain and snowfall are converted from km/h, mm and cm to mph and inches per hour. Requests use UTC, batches of up to 40 coordinates and a five-minute cache. Coverage depends on forecast horizon and rate limits. Unavailable readings are unknown. Never rely on the prototype as authorization to drive.
- Use HTTPS, a private DJANGO_SECRET_KEY, DJANGO_DEBUG=False, correct DJANGO_ALLOWED_HOSTS and trusted origins for deployment. Serve frontend and Django via one origin. Configure persistent storage and a shared cache before using multiple workers. The development cache holds plan details for 24 hours per process, extended by active watches. Verify provider terms before public or commercial use.

## Decision logic

Truck cargo is evaluated against the assessment thresholds separately from vehicle routing. Distances follow the road geometry with maneuver times distributed proportionally across each maneuver. Checkpoints are spaced by 10, 25 or 50 miles plus the final partial segment. Forecasts are matched to the nearest available hour within 30 minutes.

| Hazard | Moderate | High | Severe | No Travel |
|---|---|---|---|---|
| Wind, mph | ≥25 | ≥35 | ≥45 | ≥55 |
| Rain, in/hr | ≥0.10 | ≥0.25 | ≥0.50 | >1 |
| Snow, in/hr | ≥0.5 | ≥1 | ≥2 | >3 |

Use the highest applicable category, or Low below the first threshold. At 45–54.99 mph, cargo over 30,000 lb triggers No Travel. At 35–44.99 mph, cargo over 40,000 lb triggers at least Severe. Each segment takes the worse endpoint. Exclude No Travel and incomplete forecasts. Compare Severe miles, High miles, distance-weighted risk (Low 0 through Severe 3), then travel time.

## Performance and checks

The login page loads independently of the planner. React loads the map separately after authentication. The prebuilt MapLibre renderer is a large, separately cached asset and can trigger the Vite chunk size warning. Keep content compression enabled when hosting. The forecast slider uses 49 in-memory frames and updates two map layers in alternation without requesting weather for each slider movement.

For live checks, try London to Manchester at 50 miles, Paris to Lyon at 25 miles and Boston to New York at 10 miles. Check the recommendation against the exposure breakdown, then compare departure, +24 h and +48 h. Changes in forecast hour affect the preview. The recommendation uses arrival forecasts. Try a second account to confirm that account-specific trips stay private.

Run `venv/bin/python -m pytest` and `venv/bin/python manage.py check` in backend. Run `npm run build` in frontend. Endpoint tests use recorded roads and mocked provider calls. Check live routing and forecast availability separately.

## Navigation and weather alerts

- **Approximate GPS** shows a blue accuracy circle. Check the suggested origin or place a pin. If accuracy exceeds 75 metres, guidance and automatic rerouting pause. Retry GPS or choose View route. Guidance resumes when a fresh precise reading arrives.
- Select **Start** on an eligible live route and allow location access. Guidance matches the browser's position to the selected road geometry, updates upcoming maneuvers, and pauses instructions when off route. Press **End** to stop tracking. **Use current location** sets the origin and departure to now. Start opens a full-screen map with turn instructions, heading-up tracking and adaptive zoom. The browser requests a fresh truck route immediately if you start over 150 m from the road, after a 150 m deviation lasting six seconds during the trip, or when Severe or No Travel conditions appear ahead. Live driving requires an accurate device location. Stationary devices stay stationary. Detours require complete forecasts without Severe or No Travel checkpoints. Otherwise guidance pauses and retries. Use Upcoming turns, Fit route and Recenter to review directions.
- Enable alerts when planning, or press Start to request notification permission. Keep the trip open. In-app alerts still work when browser notifications are blocked. Speech depends on browser and device support. This is a foreground prototype, with no closed-app push service or emergency warning guarantee.
- The browser checks Django every 10 seconds for forecast updates while the plan is open. Checks skip overlapping requests. While planning, each check re-ranks eligible routes by Severe miles, High miles, distance-weighted risk and duration. While driving, checks follow the selected route using revised ETAs. Provider readings expire after five minutes, with one older checkpoint proactively refreshed per 10-second cycle across trips per process when the cache is full for that route. The heatmap refreshes every five minutes with complete coverage and retries incomplete coverage every 30 seconds. Django retries a transient provider failure once within the batch deadline and honors rate limits across requests in the same process. Weather models may update less frequently. Changes in risk category, wind of at least 3 mph, rain of 0.03 in/h or snow of 0.1 in/h can trigger an alert. Arrival estimates during navigation use elapsed route progress. The watch endpoint receives progress in seconds. Current-location planning and rerouting send the location to Django and the routing provider. Django caches live plan geometry and forecasts locally for recovery after restarts. The file cache has a 24-hour expiry. Restrict access to backend/.routeguard-plans and keep it outside served folders.
- Django shares short-lived forecast changes by approximate road area (0.1 degree cells) and trip time window. Recipient load is applied separately. This requires one shared backend. For multi-worker deployment replace the local memory cache with a shared cache. Alerts do not include another driver's identity. Saved trips that are not open do not monitor in the background.
- The map uses [Sentinel-2 cloudless 2024 by EOX](https://maps.eox.at/) with modified Copernicus Sentinel data. This non-commercial demo layer is a historical mosaic. At street-level zoom it is enlarged beyond its native resolution. Check [EOX licensing](https://cloudless.eox.at/#license) before deployment.
- When fewer than three routes are returned, the planner makes bounded supplemental truck requests using small road exclusions, different highway/toll preferences and through points. Routes with near-identical road footprints and outsized detours are filtered. No guarantee of three routes exists for every road network.

## Hosted application

[Open RouteGuard](https://routeguard-five.vercel.app). Create a separate account on the hosted site. Local SQLite users and trips stay on the development machine.

Vercel serves the Vite build and routes API and admin requests to the Django WSGI entry point in `api/index.py`. The hosted settings use HTTPS cookies, WhiteNoise for admin assets and Neon PostgreSQL for users, sessions, saved trips and the plan cache. The hot weather cache and corridor event notifications are per function instance. Drivers connected to different instances may receive updates at different times.

For a new deployment, link a Vercel project, connect a production PostgreSQL database as `DATABASE_URL`, and add a random production secret as `DJANGO_SECRET_KEY`. Set `DJANGO_ALLOWED_HOSTS` for any additional custom domains. Install the backend requirements locally. Use a trusted environment with those credentials and `DJANGO_SETTINGS_MODULE=config.hosted` to run `python backend/manage.py migrate --noinput` and `python backend/manage.py createcachetable` before serving traffic. Keep connection URLs, environment files and database dumps out of version control.

Deploy the repository root with `vercel deploy --prod` from a clean checkout. Verify `/api/health/`, signup and login, saved trips, route comparison and the forecast slider. This is a manual deployment. Updates pushed to GitHub need a fresh deployment.
