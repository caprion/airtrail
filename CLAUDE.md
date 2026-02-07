# Flight Fun - Agent Instructions

## Project Purpose

**Flight Fun** is a PWA that shows landmarks (mountains, lakes, rivers, cities) along your flight path during air travel. Users pre-load their route before boarding and use the app offline during the flight.

**Problem solved:** "What's that mountain/river/city I see from the plane window?"

## Architecture

```
PWA (Static)
├── MapLibre GL JS (map rendering, free)
├── Stadia/Stamen Terrain tiles (free tier)
├── Service Worker (offline caching)
└── GeoJSON data (routes, POIs)
```

**No backend required.** Everything is static files served from GitHub Pages or any static host.

## Key Files

| File | Purpose |
|------|---------|
| `src/index.html` | Main PWA (single HTML file with inline CSS/JS) |
| `src/sw.js` | Service Worker for offline caching |
| `src/data/routes.json` | All flight routes with coordinates |
| `src/data/all_pois.json` | Points of Interest per route |
| `src/fetch_opensky.py` | Script to fetch real flight tracks |

## Current Routes

- Bangalore ↔ Hyderabad (70 min, 500 km)
- Bangalore ↔ Delhi (165 min, 1740 km)  
- Bangalore ↔ Ayodhya (150 min, 1600 km)
- Bangalore ↔ Ghaziabad/Delhi (165 min, 1740 km)

## How It Works

1. User selects route (outbound or return)
2. App caches map tiles + POI data
3. During flight: user adjusts time slider manually (no GPS needed)
4. App shows current position on map + upcoming POIs
5. "Look Left/Right" banners appear when approaching landmarks

## Data Model

**Route:**
```json
{
  "id": "blr-hyd",
  "name": "Bangalore → Hyderabad",
  "coordinates": [[lon, lat], ...],
  "block_time_min": 70,
  "segments": [{ "name": "Climb", "start_min": 0, "end_min": 12 }, ...]
}
```

**POI:**
```json
{
  "name": "Nandi Hills",
  "type": "peak",
  "icon": "⛰️",
  "side": "L",
  "eta_min": 8,
  "lat": 13.37,
  "lon": 77.68,
  "description": "..."
}
```

## Development

```bash
cd src
python -m http.server 8080
# Open http://localhost:8080
```

## Adding Routes

1. Add route to `src/data/routes.json`
2. Add POIs to `src/data/all_pois.json` under the route ID
3. Test locally, verify POI timings

## Design Decisions

- **No GPS:** Phones in airplane mode can't get GPS fix reliably. Time-based progress is simpler.
- **No backend:** Static files = free hosting, works offline.
- **Terrain tiles:** Stamen Terrain shows elevation/rivers, more useful than standard maps.
- **Inline code:** Single HTML file keeps deployment simple.

## Coding Style

- Vanilla JS (no framework)
- Inline styles in `<style>` tag
- Keep it simple — this is a hobby project

## What NOT to Do

- Don't add a backend
- Don't require API keys for core functionality
- Don't add complex build steps
- Don't over-engineer — keep it fun!
