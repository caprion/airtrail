# ✈️ Flight Fun

**See what's below during your flight!**

A Progressive Web App that shows landmarks (mountains, lakes, rivers, cities) along your flight path. Pre-load before boarding, use offline during the flight.

## ✨ Features

- 🗺️ **Terrain maps** with hills, rivers, and elevation colors
- 📍 **Points of Interest** with descriptions and "which window" indicators
- ⏱️ **Time-based progress** — no GPS needed, just start timer at takeoff
- 👈👉 **"Look Left/Right" alerts** when passing landmarks
- 🔴 **Visibility ring** showing approximate viewable area
- 📱 **Works offline** — cache everything before your flight
- 🆓 **100% free** — no API keys, no accounts

## 🛫 Sample Route

| Route | Distance | Time |
|-------|----------|------|
| Bangalore ↔ Hyderabad | 500 km | ~70 min |

> Add your own routes! See [Adding Personal Routes](#-adding-personal-routes) below.

## 🚀 Quick Start

```bash
# Clone the repo
git clone https://github.com/yourusername/flight-fun.git
cd flight-fun

# Start local server
cd src
python -m http.server 8080

# Open in browser
# http://localhost:8080
```

## 📱 How to Use

1. **Before flight:** Open the app, select your route, let it cache
2. **Add to Home Screen** for easy access
3. **On the plane:** Open app (works offline)
4. **At takeoff:** Use slider to track time, or let it auto-advance (press Space)
5. **During flight:** Watch POIs appear, look out the correct window!

## 🏗️ Tech Stack

| Layer | Technology |
|-------|------------|
| Map | MapLibre GL JS (free, no API key) |
| Tiles | Stadia Maps / Stamen Terrain (free tier) |
| Offline | Service Worker + Cache API |
| Data | GeoJSON (routes, POIs) |
| Hosting | GitHub Pages / any static host |

## 📁 Project Structure

```
flight-fun/
├── src/
│   ├── index.html          # Main PWA
│   ├── sw.js               # Service Worker
│   ├── manifest.json       # PWA manifest
│   ├── fetch_opensky.py    # Fetch real flight tracks
│   └── data/
│       ├── routes.json     # All flight routes
│       └── all_pois.json   # Points of Interest
├── .memory/                # Project memory for AI agents
├── README.md
└── CLAUDE.md
```

## 🗺️ Route Calculation

Routes are calculated using:
1. **Great-circle interpolation** between origin/destination
2. **Manual waypoints** approximating typical flight paths
3. **Historical ADS-B data** from OpenSky Network (when available)

For more accurate routes, run:
```bash
pip install httpx
python src/fetch_opensky.py
```

## 📍 POI Sources

- **OpenStreetMap** (OSM) via Overpass API
- **Manual curation** for major landmarks
- **SRTM elevation data** (NASA)

All data is ODbL licensed (attribution required).

## 🌐 Deployment

```bash
# Deploy to GitHub Pages
git add .
git commit -m "Update routes"
git push origin main
# Enable GitHub Pages in repo settings → Source: main branch, /src folder
```

Or deploy to Netlify/Vercel/Cloudflare Pages for free.

## 🔐 Adding Personal Routes

Your personal routes are stored in `src/data/private/` which is **gitignored** (not pushed to GitHub).

1. Create the private folder:
   ```bash
   mkdir src/data/private
   ```

2. Create `src/data/private/routes.json`:
   ```json
   {
     "routes": [
       {
         "id": "blr-del",
         "name": "Bangalore → Delhi",
         "reverse_name": "Delhi → Bangalore",
         "origin": { "code": "BLR", "icao": "VOBL", "name": "Bangalore", "lat": 13.1986, "lon": 77.7068 },
         "destination": { "code": "DEL", "icao": "VIDP", "name": "Delhi", "lat": 28.5562, "lon": 77.1000 },
         "block_time_min": 165,
         "distance_km": 1740,
         "coordinates": [[77.7068, 13.1986], ..., [77.1000, 28.5562]],
         "segments": [
           { "name": "Taxi & Climb", "start_min": 0, "end_min": 20 },
           { "name": "Cruise", "start_min": 20, "end_min": 145 },
           { "name": "Descent & Landing", "start_min": 145, "end_min": 165 }
         ]
       }
     ]
   }
   ```

3. Create `src/data/private/all_pois.json`:
   ```json
   {
     "pois": {
       "blr-del": [
         { "name": "Nandi Hills", "type": "peak", "icon": "⛰️", "side": "L", "eta_min": 8, "lat": 13.37, "lon": 77.68, "description": "..." },
         ...
       ]
     }
   }
   ```

4. Refresh app — your routes will appear automatically!

## 🤝 Contributing

1. Fork the repo
2. Add new **sample** routes to `src/data/routes.json`
3. Add POIs to `src/data/all_pois.json`
4. Submit a PR!

## 📜 License

MIT License. Data from OpenStreetMap is ODbL.

## 🙏 Credits

- [MapLibre GL JS](https://maplibre.org/) — Open source map rendering
- [Stadia Maps](https://stadiamaps.com/) — Free terrain tiles
- [OpenStreetMap](https://openstreetmap.org/) — POI data
- [OpenSky Network](https://opensky-network.org/) — Flight tracking data

---

Made with ❤️ for curious window-seat travelers
