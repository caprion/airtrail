# Flight Fun - Project Context

## Goal

Build a PWA that shows **what's below during your flight** — mountains, rivers, lakes, cities — with offline support. 

**Use case:** You're on a flight, looking out the window, wondering "What's that?" This app tells you.

## Current Status

✅ **Working Prototype**
- 4 routes: BLR↔HYD, BLR↔DEL, BLR↔AYJ, BLR↔GZB
- Terrain map (Stamen Terrain via Stadia)
- Time-based position tracking (no GPS needed)
- POI list with ETA and window side indicators
- "Look Left/Right" visual cues
- Visibility ring showing viewable area
- Offline via Service Worker

## Architecture Decisions

| Decision | Choice | Rationale |
|----------|--------|-----------|
| Map library | MapLibre GL JS | Free, no API key, vector tiles |
| Tiles | Stadia Stamen Terrain | Free tier, shows terrain colors |
| Offline | Service Worker + Cache API | Works in all browsers |
| Data format | GeoJSON | Easy to edit, standard format |
| Framework | None (vanilla JS) | Simple, no build step |
| Hosting | GitHub Pages | Free, HTTPS, easy deploy |

## Route Calculation

Routes are approximated using:
1. Great-circle interpolation between airports
2. Manual waypoints for curvature
3. OpenSky historical data (optional, for accuracy)

## POI Sources

- OpenStreetMap (peaks, rivers, lakes, cities)
- Manual curation for important landmarks
- SRTM for elevation verification

## Key Learnings

1. **GPS doesn't work reliably in flight** — phones in airplane mode can't get a fix. Time-based progress is the solution.
2. **Google Maps ToS forbids offline caching** — use MapLibre + OSM instead.
3. **OpenSky coverage in India is patchy** — manual routes work better for now.
4. **Stamen Terrain is great** — shows hills, rivers, greenery clearly.

## Next Steps

- [ ] Add more routes (BLR↔MUM, BLR↔CCU, etc.)
- [ ] Fetch more POIs from OSM Overpass
- [ ] Add photos for major landmarks
- [ ] "What's that?" tap mode
- [ ] Deploy to GitHub Pages
- [ ] Test on actual flights!

---
Last updated: 2026-02-06
