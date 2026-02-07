"""
OpenSky Network - Fetch Historical Flight Tracks

Fetches historical flight tracks for IndiGo BLR <-> HYD routes.
Outputs route.json for the PWA.

Usage:
    python fetch_opensky.py

Requires:
    pip install httpx

Note: OpenSky public API has rate limits and delays.
      For better coverage, create a free account at opensky-network.org
"""

import httpx
import json
import time
from datetime import datetime, timedelta
from pathlib import Path

# OpenSky API endpoints
OPENSKY_BASE = "https://opensky-network.org/api"

# Airports
AIRPORTS = {
    "BLR": {"icao": "VOBL", "lat": 13.1986, "lon": 77.7068, "name": "Bangalore"},
    "HYD": {"icao": "VOHS", "lat": 17.2403, "lon": 78.4296, "name": "Hyderabad"},
}

# IndiGo ICAO prefix
INDIGO_ICAO = "IGO"


def fetch_departures(airport_icao: str, begin: int, end: int) -> list:
    """Fetch departures from an airport in a time range."""
    url = f"{OPENSKY_BASE}/flights/departure"
    params = {"airport": airport_icao, "begin": begin, "end": end}
    
    try:
        resp = httpx.get(url, params=params, timeout=30)
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        print(f"Error fetching departures: {e}")
        return []


def fetch_track(icao24: str, flight_time: int) -> dict | None:
    """Fetch track for a specific aircraft at a given time."""
    url = f"{OPENSKY_BASE}/tracks/all"
    params = {"icao24": icao24, "time": flight_time}
    
    try:
        resp = httpx.get(url, params=params, timeout=30)
        if resp.status_code == 200:
            return resp.json()
        return None
    except Exception as e:
        print(f"Error fetching track for {icao24}: {e}")
        return None


def find_indigo_flights(departures: list, dest_icao: str) -> list:
    """Filter for IndiGo flights to destination."""
    flights = []
    for dep in departures:
        callsign = (dep.get("callsign") or "").strip()
        est_arrival = dep.get("estArrivalAirport")
        
        # Check if IndiGo and going to our destination
        if callsign.startswith("6E") or callsign.startswith("IGO"):
            if est_arrival == dest_icao:
                flights.append(dep)
    
    return flights


def track_to_geojson(track: dict, flight_info: dict) -> dict:
    """Convert OpenSky track to GeoJSON LineString."""
    path = track.get("path", [])
    
    # Extract coordinates [lon, lat]
    coords = []
    for point in path:
        if point[1] is not None and point[2] is not None:
            coords.append([point[2], point[1]])  # [lon, lat]
    
    return {
        "type": "Feature",
        "properties": {
            "callsign": track.get("callsign", "").strip(),
            "icao24": track.get("icao24"),
            "origin": flight_info.get("estDepartureAirport"),
            "destination": flight_info.get("estArrivalAirport"),
            "start_time": flight_info.get("firstSeen"),
            "end_time": flight_info.get("lastSeen"),
        },
        "geometry": {
            "type": "LineString",
            "coordinates": coords
        }
    }


def average_tracks(tracks: list) -> list:
    """Average multiple tracks into a single smooth route."""
    if not tracks:
        return []
    
    # For simplicity, use the track with most points
    best = max(tracks, key=lambda t: len(t["geometry"]["coordinates"]))
    return best["geometry"]["coordinates"]


def save_route(coords: list, origin: str, dest: str, output_path: Path):
    """Save route as JSON for PWA."""
    block_time = 70  # minutes
    
    route_data = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {
                    "name": f"{origin} → {dest}",
                    "origin": AIRPORTS[origin]["icao"],
                    "destination": AIRPORTS[dest]["icao"],
                    "block_time_min": block_time
                },
                "geometry": {
                    "type": "LineString",
                    "coordinates": coords
                }
            }
        ],
        "segments": [
            {"name": "Taxi & Climb", "start_min": 0, "end_min": 12, "start_idx": 0, "end_idx": int(len(coords) * 0.17)},
            {"name": "Cruise", "start_min": 12, "end_min": 55, "start_idx": int(len(coords) * 0.17), "end_idx": int(len(coords) * 0.78)},
            {"name": "Descent & Landing", "start_min": 55, "end_min": 70, "start_idx": int(len(coords) * 0.78), "end_idx": len(coords) - 1}
        ]
    }
    
    with open(output_path, "w") as f:
        json.dump(route_data, f, indent=2)
    
    print(f"Saved route to {output_path}")


def main():
    print("🛫 OpenSky Historical Flight Fetcher")
    print("=" * 50)
    
    # Look back 7 days
    now = int(datetime.now().timestamp())
    week_ago = int((datetime.now() - timedelta(days=7)).timestamp())
    
    print(f"\nSearching for IndiGo BLR → HYD flights in past 7 days...")
    
    # Fetch departures from BLR
    departures = fetch_departures(AIRPORTS["BLR"]["icao"], week_ago, now)
    print(f"Found {len(departures)} total departures from BLR")
    
    # Filter for IndiGo to HYD
    indigo_flights = find_indigo_flights(departures, AIRPORTS["HYD"]["icao"])
    print(f"Found {len(indigo_flights)} IndiGo flights to HYD")
    
    if not indigo_flights:
        print("\n⚠️  No flights found. OpenSky may have limited coverage for India.")
        print("    Using manual route instead.\n")
        
        # Fall back to manual route
        manual_coords = [
            [77.7068, 13.1986],  # BLR
            [77.7200, 13.2800],
            [77.7500, 13.4000],
            [77.7800, 13.5500],
            [77.8200, 13.7500],
            [77.8800, 14.0000],
            [77.9500, 14.3000],
            [78.0500, 14.6000],
            [78.1500, 14.9000],
            [78.2500, 15.2000],
            [78.3500, 15.5000],
            [78.4000, 15.8000],
            [78.4300, 16.1000],
            [78.4500, 16.4000],
            [78.4600, 16.7000],
            [78.4500, 17.0000],
            [78.4300, 17.2400],
            [78.4296, 17.2403],  # HYD
        ]
        
        output = Path(__file__).parent / "data" / "route.json"
        save_route(manual_coords, "BLR", "HYD", output)
        return
    
    # Fetch tracks for found flights
    tracks = []
    for i, flight in enumerate(indigo_flights[:5]):  # Limit to 5 to avoid rate limits
        print(f"\nFetching track {i+1}/{min(5, len(indigo_flights))}...")
        
        icao24 = flight.get("icao24")
        first_seen = flight.get("firstSeen")
        
        if icao24 and first_seen:
            time.sleep(1)  # Rate limit
            track = fetch_track(icao24, first_seen)
            
            if track and track.get("path"):
                geojson = track_to_geojson(track, flight)
                if len(geojson["geometry"]["coordinates"]) > 5:
                    tracks.append(geojson)
                    print(f"  ✓ Got track with {len(geojson['geometry']['coordinates'])} points")
    
    if tracks:
        print(f"\n✅ Successfully fetched {len(tracks)} tracks")
        
        # Average tracks
        coords = average_tracks(tracks)
        
        # Save route
        output = Path(__file__).parent / "data" / "route.json"
        save_route(coords, "BLR", "HYD", output)
    else:
        print("\n⚠️  Could not fetch any tracks. Using manual route.")


if __name__ == "__main__":
    main()
