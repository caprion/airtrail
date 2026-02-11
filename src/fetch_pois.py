"""
POI Discovery Script for Flight Fun

Fetches Points of Interest along a flight route from:
1. OpenStreetMap (via Overpass API) - peaks, rivers, lakes, temples, forts
2. Wikipedia (via Geosearch API) - articles with coordinates

Outputs:
- Approved POIs (high-confidence, auto-included)
- Pending POIs (need manual review)

Usage:
    python fetch_pois.py --route blr-hyd
    python fetch_pois.py --route blr-hyd --corridor-km 40

Requires:
    pip install httpx
"""

import httpx
import json
import math
import argparse
from pathlib import Path
from dataclasses import dataclass, field, asdict
from typing import Optional


# === Configuration ===

CORRIDOR_KM = 30  # Default corridor width on each side of flight path
MIN_SCORE_AUTO_APPROVE = 60  # POIs with score >= this are auto-approved

# Overpass API endpoint
OVERPASS_URL = "https://overpass-api.de/api/interpreter"

# Wikipedia API endpoint  
WIKIPEDIA_API = "https://en.wikipedia.org/w/api.php"

# User-Agent for API requests (required by Wikipedia)
USER_AGENT = "FlightFun/1.0 (https://github.com/example/flight-fun; contact@example.com)"

# POI type definitions with base scores
POI_TYPES = {
    # Natural features
    "peak": {"icon": "⛰️", "base_score": 50, "osm_tags": [("natural", "peak")]},
    "river": {"icon": "💧", "base_score": 40, "osm_tags": [("waterway", "river")]},
    "lake": {"icon": "🏞️", "base_score": 45, "osm_tags": [("natural", "water"), ("water", "lake"), ("water", "reservoir")]},
    "reservoir": {"icon": "🏞️", "base_score": 50, "osm_tags": [("landuse", "reservoir"), ("water", "reservoir")]},
    "forest": {"icon": "🌲", "base_score": 30, "osm_tags": [("landuse", "forest"), ("natural", "wood")]},
    "gorge": {"icon": "🏜️", "base_score": 45, "osm_tags": [("natural", "gorge"), ("natural", "valley")]},
    
    # Human-made landmarks
    "city": {"icon": "🏙️", "base_score": 40, "osm_tags": [("place", "city")]},
    "town": {"icon": "🏘️", "base_score": 25, "osm_tags": [("place", "town")]},
    "dam": {"icon": "🚧", "base_score": 60, "osm_tags": [("waterway", "dam")]},
    "fort": {"icon": "🏰", "base_score": 55, "osm_tags": [("historic", "fort"), ("historic", "castle")]},
    "temple": {"icon": "🛕", "base_score": 35, "osm_tags": [("amenity", "place_of_worship")]},
    "ruins": {"icon": "🏛️", "base_score": 40, "osm_tags": [("historic", "ruins"), ("historic", "archaeological_site")]},
    
    # Infrastructure (visible from air)
    "solar_farm": {"icon": "☀️", "base_score": 55, "osm_tags": [("plant:source", "solar"), ("power", "plant")]},
    "wind_farm": {"icon": "🌬️", "base_score": 50, "osm_tags": [("plant:source", "wind")]},
    "airport": {"icon": "✈️", "base_score": 60, "osm_tags": [("aeroway", "aerodrome")]},
    "quarry": {"icon": "�ite", "base_score": 35, "osm_tags": [("landuse", "quarry")]},
}


@dataclass
class POICandidate:
    """A potential Point of Interest."""
    name: str
    type: str
    lat: float
    lon: float
    icon: str = ""
    description: str = ""
    source: str = ""  # "osm", "wikipedia", "merged"
    
    # Scoring factors
    base_score: int = 0
    wikipedia_score: int = 0  # Bonus for having Wikipedia article
    size_score: int = 0       # Bonus for large features
    elevation_score: int = 0  # Bonus for peaks with elevation
    
    # Metadata
    osm_id: Optional[str] = None
    wikipedia_url: Optional[str] = None
    wikidata_id: Optional[str] = None
    elevation_m: Optional[int] = None
    population: Optional[int] = None
    
    # Calculated fields
    distance_from_path_km: float = 0.0
    eta_min: int = 0
    side: str = ""  # "L" or "R"
    
    # Review status
    approved: bool = False
    review_notes: str = ""
    
    @property
    def total_score(self) -> int:
        return self.base_score + self.wikipedia_score + self.size_score + self.elevation_score
    
    def to_poi_json(self) -> dict:
        """Convert to the POI format used by the app."""
        return {
            "name": self.name,
            "type": self.type,
            "icon": self.icon,
            "side": self.side,
            "eta_min": self.eta_min,
            "lat": round(self.lat, 4),
            "lon": round(self.lon, 4),
            "description": self.description,
        }


def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate distance between two points in km."""
    R = 6371  # Earth's radius in km
    
    lat1_rad = math.radians(lat1)
    lat2_rad = math.radians(lat2)
    delta_lat = math.radians(lat2 - lat1)
    delta_lon = math.radians(lon2 - lon1)
    
    a = math.sin(delta_lat/2)**2 + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(delta_lon/2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))
    
    return R * c


def point_to_line_distance(point_lat: float, point_lon: float, 
                            line_start: tuple, line_end: tuple) -> float:
    """Calculate perpendicular distance from a point to a line segment in km."""
    # Simplified: find closest point on line segment
    x0, y0 = point_lon, point_lat
    x1, y1 = line_start[0], line_start[1]
    x2, y2 = line_end[0], line_end[1]
    
    # Vector from start to end
    dx = x2 - x1
    dy = y2 - y1
    
    if dx == 0 and dy == 0:
        # Line segment is a point
        return haversine_distance(point_lat, point_lon, y1, x1)
    
    # Parameter t for closest point on infinite line
    t = max(0, min(1, ((x0 - x1) * dx + (y0 - y1) * dy) / (dx * dx + dy * dy)))
    
    # Closest point on segment
    closest_x = x1 + t * dx
    closest_y = y1 + t * dy
    
    return haversine_distance(point_lat, point_lon, closest_y, closest_x)


def get_corridor_bbox(coordinates: list, corridor_km: float) -> tuple:
    """Get bounding box for the flight corridor."""
    lats = [c[1] for c in coordinates]
    lons = [c[0] for c in coordinates]
    
    # Add padding for corridor width (rough approximation)
    lat_padding = corridor_km / 111  # ~111 km per degree latitude
    lon_padding = corridor_km / (111 * math.cos(math.radians(sum(lats)/len(lats))))
    
    return (
        min(lats) - lat_padding,  # south
        min(lons) - lon_padding,  # west
        max(lats) + lat_padding,  # north
        max(lons) + lon_padding   # east
    )


def build_overpass_query(bbox: tuple, poi_types: list) -> str:
    """Build Overpass QL query for POI types within bbox."""
    south, west, north, east = bbox
    bbox_str = f"{south},{west},{north},{east}"
    
    # Build query parts for each POI type
    query_parts = []
    
    for poi_type in poi_types:
        type_info = POI_TYPES.get(poi_type, {})
        for tag_key, tag_value in type_info.get("osm_tags", []):
            # Query nodes, ways, and relations
            query_parts.append(f'node["{tag_key}"="{tag_value}"]({bbox_str});')
            query_parts.append(f'way["{tag_key}"="{tag_value}"]({bbox_str});')
    
    query = f"""
[out:json][timeout:60];
(
  {chr(10).join(query_parts)}
);
out center tags;
"""
    return query


def fetch_osm_pois(coordinates: list, corridor_km: float) -> list[POICandidate]:
    """Fetch POIs from OpenStreetMap via Overpass API."""
    print("  Querying OpenStreetMap (Overpass API)...")
    
    bbox = get_corridor_bbox(coordinates, corridor_km)
    query = build_overpass_query(bbox, list(POI_TYPES.keys()))
    
    try:
        resp = httpx.post(OVERPASS_URL, data={"data": query}, timeout=90)
        resp.raise_for_status()
        data = resp.json()
    except Exception as e:
        print(f"  ⚠️  Overpass API error: {e}")
        return []
    
    elements = data.get("elements", [])
    print(f"  Found {len(elements)} raw OSM elements")
    
    candidates = []
    for elem in elements:
        tags = elem.get("tags", {})
        
        # Get coordinates (center for ways/relations)
        if "center" in elem:
            lat = elem["center"]["lat"]
            lon = elem["center"]["lon"]
        else:
            lat = elem.get("lat")
            lon = elem.get("lon")
        
        if not lat or not lon:
            continue
        
        # Determine POI type from tags
        poi_type = None
        for ptype, pinfo in POI_TYPES.items():
            for tag_key, tag_value in pinfo.get("osm_tags", []):
                if tags.get(tag_key) == tag_value:
                    poi_type = ptype
                    break
            if poi_type:
                break
        
        if not poi_type:
            continue
        
        # Get name (prefer English)
        name = tags.get("name:en") or tags.get("name") or tags.get("alt_name")
        if not name:
            continue  # Skip unnamed features
        
        # Skip if name is not in Latin script (likely non-English)
        if name and not any(c.isascii() and c.isalpha() for c in name):
            # Try alternate names
            name = tags.get("name:en") or tags.get("alt_name")
            if not name:
                continue
        
        type_info = POI_TYPES[poi_type]
        
        candidate = POICandidate(
            name=name,
            type=poi_type,
            lat=lat,
            lon=lon,
            icon=type_info["icon"],
            base_score=type_info["base_score"],
            source="osm",
            osm_id=f"{elem.get('type', 'node')}/{elem.get('id')}",
            wikidata_id=tags.get("wikidata"),
        )
        
        # Extract additional metadata
        if "ele" in tags:
            try:
                candidate.elevation_m = int(float(tags["ele"]))
                candidate.elevation_score = min(20, candidate.elevation_m // 100)
            except:
                pass
        
        if "population" in tags:
            try:
                candidate.population = int(tags["population"])
                if candidate.population > 100000:
                    candidate.size_score = 20
                elif candidate.population > 50000:
                    candidate.size_score = 10
            except:
                pass
        
        # Build description from tags
        desc_parts = []
        if candidate.elevation_m:
            desc_parts.append(f"{candidate.elevation_m}m elevation")
        if candidate.population:
            desc_parts.append(f"Pop. {candidate.population:,}")
        if tags.get("description"):
            desc_parts.append(tags["description"])
        candidate.description = ". ".join(desc_parts) if desc_parts else ""
        
        candidates.append(candidate)
    
    print(f"  Extracted {len(candidates)} named POI candidates from OSM")
    return candidates


def fetch_wikipedia_pois(coordinates: list, corridor_km: float) -> list[POICandidate]:
    """Fetch POIs from Wikipedia Geosearch API."""
    print("  Querying Wikipedia Geosearch...")
    
    candidates = []
    seen_titles = set()
    
    # Sample points along the route for geosearch
    sample_interval = max(1, len(coordinates) // 10)
    sample_points = coordinates[::sample_interval]
    
    for lon, lat in sample_points:
        try:
            params = {
                "action": "query",
                "list": "geosearch",
                "gscoord": f"{lat}|{lon}",
                "gsradius": min(10000, int(corridor_km * 1000)),  # Max 10km per query
                "gslimit": 50,
                "format": "json",
            }
            headers = {"User-Agent": USER_AGENT}
            resp = httpx.get(WIKIPEDIA_API, params=params, headers=headers, timeout=30)
            resp.raise_for_status()
            data = resp.json()
            
            for item in data.get("query", {}).get("geosearch", []):
                title = item["title"]
                if title in seen_titles:
                    continue
                seen_titles.add(title)
                
                candidate = POICandidate(
                    name=title,
                    type="landmark",  # Generic type, will be refined
                    lat=item["lat"],
                    lon=item["lon"],
                    icon="📍",
                    base_score=30,
                    wikipedia_score=25,  # Bonus for having Wikipedia article
                    source="wikipedia",
                    wikipedia_url=f"https://en.wikipedia.org/wiki/{title.replace(' ', '_')}",
                )
                candidates.append(candidate)
                
        except Exception as e:
            print(f"  ⚠️  Wikipedia API error for ({lat}, {lon}): {e}")
            continue
    
    print(f"  Found {len(candidates)} Wikipedia articles with coordinates")
    return candidates


def fetch_wikipedia_extracts(candidates: list[POICandidate]) -> list[POICandidate]:
    """Fetch short descriptions from Wikipedia for candidates."""
    print("  Fetching Wikipedia descriptions...")
    
    # Batch titles (API limit is 50)
    wiki_candidates = [c for c in candidates if c.wikipedia_url]
    
    for i in range(0, len(wiki_candidates), 20):
        batch = wiki_candidates[i:i+20]
        titles = "|".join(c.name for c in batch)
        
        try:
            params = {
                "action": "query",
                "titles": titles,
                "prop": "extracts|pageprops",
                "exintro": True,
                "explaintext": True,
                "exsentences": 2,
                "format": "json",
            }
            headers = {"User-Agent": USER_AGENT}
            resp = httpx.get(WIKIPEDIA_API, params=params, headers=headers, timeout=30)
            resp.raise_for_status()
            data = resp.json()
            
            pages = data.get("query", {}).get("pages", {})
            for page in pages.values():
                title = page.get("title")
                extract = page.get("extract", "").strip()
                wikidata_id = page.get("pageprops", {}).get("wikibase_item")
                
                # Find matching candidate
                for c in batch:
                    if c.name == title:
                        if extract:
                            # Truncate to ~100 chars
                            c.description = extract[:150].rsplit(" ", 1)[0] + "..." if len(extract) > 150 else extract
                        if wikidata_id:
                            c.wikidata_id = wikidata_id
                        break
                        
        except Exception as e:
            print(f"  ⚠️  Wikipedia extract error: {e}")
    
    return candidates


def merge_candidates(osm_candidates: list, wiki_candidates: list) -> list[POICandidate]:
    """Merge OSM and Wikipedia candidates, combining duplicates."""
    print("  Merging and deduplicating candidates...")
    
    merged = {}
    
    # First, add all OSM candidates
    for c in osm_candidates:
        key = (round(c.lat, 2), round(c.lon, 2), c.name.lower())
        merged[key] = c
    
    # Then merge Wikipedia candidates
    for wiki_c in wiki_candidates:
        matched = False
        
        # Try to find a matching OSM candidate
        for key, osm_c in merged.items():
            # Check if same location (within ~1km) and similar name
            dist = haversine_distance(wiki_c.lat, wiki_c.lon, osm_c.lat, osm_c.lon)
            name_match = (wiki_c.name.lower() in osm_c.name.lower() or 
                         osm_c.name.lower() in wiki_c.name.lower())
            
            if dist < 2 and name_match:
                # Merge: add Wikipedia data to OSM candidate
                osm_c.wikipedia_url = wiki_c.wikipedia_url
                osm_c.wikipedia_score = 25
                if wiki_c.description and not osm_c.description:
                    osm_c.description = wiki_c.description
                osm_c.source = "merged"
                matched = True
                break
        
        if not matched:
            # Add as new candidate
            key = (round(wiki_c.lat, 2), round(wiki_c.lon, 2), wiki_c.name.lower())
            if key not in merged:
                merged[key] = wiki_c
    
    print(f"  Merged to {len(merged)} unique candidates")
    return list(merged.values())


def calculate_position_info(candidates: list[POICandidate], 
                            coordinates: list, 
                            block_time_min: int,
                            corridor_km: float) -> list[POICandidate]:
    """Calculate ETA, side, and distance from path for each candidate."""
    print("  Calculating position info (ETA, side, distance)...")
    
    total_distance = 0
    segment_distances = [0]  # Cumulative distance at each coordinate
    
    for i in range(1, len(coordinates)):
        dist = haversine_distance(
            coordinates[i-1][1], coordinates[i-1][0],
            coordinates[i][1], coordinates[i][0]
        )
        total_distance += dist
        segment_distances.append(total_distance)
    
    filtered = []
    
    for c in candidates:
        # Find closest segment
        min_dist = float('inf')
        closest_segment = 0
        
        for i in range(len(coordinates) - 1):
            dist = point_to_line_distance(
                c.lat, c.lon,
                (coordinates[i][0], coordinates[i][1]),
                (coordinates[i+1][0], coordinates[i+1][1])
            )
            if dist < min_dist:
                min_dist = dist
                closest_segment = i
        
        c.distance_from_path_km = min_dist
        
        # Filter out POIs too far from path
        if min_dist > corridor_km:
            continue
        
        # Calculate ETA based on position along route
        progress = segment_distances[closest_segment] / total_distance
        c.eta_min = int(progress * block_time_min)
        
        # Determine side (L/R) based on cross product
        seg_start = coordinates[closest_segment]
        seg_end = coordinates[closest_segment + 1]
        
        # Vector from segment start to POI
        dx = c.lon - seg_start[0]
        dy = c.lat - seg_start[1]
        
        # Vector along segment
        seg_dx = seg_end[0] - seg_start[0]
        seg_dy = seg_end[1] - seg_start[1]
        
        # Cross product determines side
        cross = seg_dx * dy - seg_dy * dx
        c.side = "L" if cross > 0 else "R"
        
        filtered.append(c)
    
    print(f"  {len(filtered)} candidates within {corridor_km}km corridor")
    return filtered


def score_and_approve(candidates: list[POICandidate], block_time_min: int) -> list[POICandidate]:
    """Score candidates and auto-approve high-confidence ones."""
    print(f"  Scoring candidates (auto-approve threshold: {MIN_SCORE_AUTO_APPROVE})...")
    
    # Key types that get auto-approved if they meet score threshold
    key_types = {"dam", "reservoir", "city", "peak", "fort", "airport", "solar_farm"}
    
    # Types that are less interesting from the air
    low_interest_types = {"landmark", "town", "temple"}
    
    approved = 0
    for c in candidates:
        # Skip POIs during taxi (first 3 min) and final approach (last 3 min)
        # These are hard to see and the plane is too low/busy
        if c.eta_min < 3 or c.eta_min > block_time_min - 3:
            c.review_notes = "During takeoff/landing phase"
            continue
        
        # Distance penalty (closer to path = better)
        if c.distance_from_path_km < 5:
            c.size_score += 10
        elif c.distance_from_path_km > 20:
            c.base_score -= 10
        
        # Penalty for generic landmarks without good descriptions
        if c.type in low_interest_types:
            if not c.description or len(c.description) < 50:
                c.base_score -= 15
        
        # Auto-approve logic
        if c.total_score >= MIN_SCORE_AUTO_APPROVE:
            if c.type in key_types:
                c.approved = True
                approved += 1
            # Landmarks need good descriptions to be auto-approved
            elif c.wikipedia_url and len(c.description or "") > 80:
                c.approved = True
                approved += 1
        
        # Add review notes
        notes = []
        if c.total_score < 40:
            notes.append("Low score")
        if not c.description:
            notes.append("No description")
        if c.distance_from_path_km > 15:
            notes.append(f"Far from path ({c.distance_from_path_km:.0f}km)")
        c.review_notes = "; ".join(notes)
    
    print(f"  Auto-approved {approved} POIs, {len(candidates) - approved} pending review")
    return candidates


def deduplicate_pois(candidates: list[POICandidate]) -> list[POICandidate]:
    """Remove duplicate POIs (same name or very close location)."""
    seen = {}  # (name_normalized) -> best candidate
    
    for c in candidates:
        # Normalize name for comparison
        name_key = c.name.lower().replace(" ", "").replace("-", "")
        
        if name_key in seen:
            existing = seen[name_key]
            # Keep the one with higher score or better description
            if c.total_score > existing.total_score or (len(c.description or "") > len(existing.description or "")):
                seen[name_key] = c
        else:
            seen[name_key] = c
    
    return list(seen.values())


def save_results(candidates: list[POICandidate], route_id: str, output_dir: Path):
    """Save approved and pending POIs to separate files."""
    
    # Deduplicate first
    candidates = deduplicate_pois(candidates)
    
    # Sort by ETA
    candidates.sort(key=lambda c: c.eta_min)
    
    approved = [c for c in candidates if c.approved]
    pending = [c for c in candidates if not c.approved]
    
    # Save approved POIs (ready to use)
    approved_file = output_dir / f"{route_id}_pois_approved.json"
    approved_data = {
        "route_id": route_id,
        "generated": True,
        "pois": [c.to_poi_json() for c in approved]
    }
    with open(approved_file, "w") as f:
        json.dump(approved_data, f, indent=2)
    print(f"\n✅ Saved {len(approved)} approved POIs to {approved_file}")
    
    # Save pending POIs (need review)
    pending_file = output_dir / f"{route_id}_pois_pending.json"
    pending_data = {
        "route_id": route_id,
        "review_required": True,
        "candidates": [
            {
                **c.to_poi_json(),
                "score": c.total_score,
                "source": c.source,
                "wikipedia_url": c.wikipedia_url,
                "distance_from_path_km": round(c.distance_from_path_km, 1),
                "review_notes": c.review_notes,
            }
            for c in pending
        ]
    }
    with open(pending_file, "w") as f:
        json.dump(pending_data, f, indent=2)
    print(f"📋 Saved {len(pending)} pending POIs to {pending_file}")
    
    # Print summary
    print(f"\n{'='*50}")
    print("APPROVED POIs (ready to use):")
    print(f"{'='*50}")
    for c in approved:
        print(f"  {c.eta_min:3d} min | {c.side} | {c.icon} {c.name} ({c.type})")
    
    print(f"\n{'='*50}")
    print("PENDING POIs (top 20 by score):")
    print(f"{'='*50}")
    pending.sort(key=lambda c: c.total_score, reverse=True)
    for c in pending[:20]:
        print(f"  Score {c.total_score:3d} | {c.eta_min:3d} min | {c.icon} {c.name} - {c.review_notes}")


def main():
    parser = argparse.ArgumentParser(description="Discover POIs along a flight route")
    parser.add_argument("--route", required=True, help="Route ID (e.g., blr-hyd)")
    parser.add_argument("--corridor-km", type=int, default=CORRIDOR_KM, 
                       help=f"Corridor width in km (default: {CORRIDOR_KM})")
    parser.add_argument("--routes-file", default="data/routes.json",
                       help="Path to routes.json")
    args = parser.parse_args()
    
    # Load route
    src_dir = Path(__file__).parent
    routes_file = src_dir / args.routes_file
    
    with open(routes_file) as f:
        routes_data = json.load(f)
    
    route = None
    for r in routes_data["routes"]:
        if r["id"] == args.route:
            route = r
            break
    
    if not route:
        print(f"❌ Route '{args.route}' not found in {routes_file}")
        return
    
    print(f"\n🛫 POI Discovery for {route['name']}")
    print(f"   Distance: {route['distance_km']} km")
    print(f"   Block time: {route['block_time_min']} min")
    print(f"   Corridor: ±{args.corridor_km} km")
    print(f"{'='*50}\n")
    
    coordinates = route["coordinates"]
    block_time = route["block_time_min"]
    
    # Fetch POIs from sources
    print("📡 Fetching POI data...")
    osm_candidates = fetch_osm_pois(coordinates, args.corridor_km)
    wiki_candidates = fetch_wikipedia_pois(coordinates, args.corridor_km)
    
    # Fetch Wikipedia descriptions
    all_candidates = osm_candidates + wiki_candidates
    all_candidates = fetch_wikipedia_extracts(all_candidates)
    
    # Merge duplicates
    print("\n🔀 Processing candidates...")
    merged = merge_candidates(osm_candidates, wiki_candidates)
    
    # Calculate position info
    positioned = calculate_position_info(merged, coordinates, block_time, args.corridor_km)
    
    # Score and auto-approve
    scored = score_and_approve(positioned, block_time)
    
    # Save results
    output_dir = src_dir / "data"
    save_results(scored, args.route, output_dir)
    
    print(f"\n✨ Done! Review pending POIs and move approved ones to all_pois.json")


if __name__ == "__main__":
    main()
