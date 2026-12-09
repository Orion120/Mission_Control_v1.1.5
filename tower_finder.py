# tower_finder.py
import math
import os

POSSIBLE_CSV_PATHS = [
    "data/towers_regional.csv",
    "towers_regional.csv",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "towers_regional.csv"),
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "towers_regional.csv")
]


def get_cardinal_direction(deg):
    points = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
              "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]
    idx = round(deg / 22.5) % 16
    return points[idx]


def calculate_distance_and_azimuth(lat1, lon1, lat2, lon2):
    R = 3958.8  # Earth radius in statute miles
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)

    # Haversine distance
    a = math.sin(dphi / 2.0)**2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0)**2
    distance = 2.0 * R * math.asin(math.sqrt(a))

    # Bearing from Router to Tower
    y = math.sin(dlambda) * math.cos(phi2)
    x = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(dlambda)
    azimuth = (math.degrees(math.atan2(y, x)) + 360.0) % 360.0

    return round(distance, 2), round(azimuth, 1)


def _locate_csv_file(custom_path=None):
    if custom_path and os.path.isfile(custom_path):
        return custom_path
    for p in POSSIBLE_CSV_PATHS:
        if os.path.isfile(p):
            return p
    return None


def _split_csv_row(line):
    """Splits a CSV line while respecting double-quoted fields containing commas."""
    fields = []
    current = []
    in_quotes = False
    i = 0
    length = len(line)
    while i < length:
        ch = line[i]
        if ch == '"':
            if in_quotes and i + 1 < length and line[i + 1] == '"':
                current.append('"')
                i += 1
            else:
                in_quotes = not in_quotes
        elif ch == ',' and not in_quotes:
            fields.append(''.join(current).strip())
            current = []
        else:
            current.append(ch)
        i += 1
    fields.append(''.join(current).strip())
    return fields


def find_top_3_towers(router_lat, router_lon, csv_path=None):
    """
    Finds the 3 closest distinct physical tower poles within 35 miles
    and extracts their Cell ID, Band, and Sector Azimuth.
    """
    if router_lat in ('N/A', None, '') or router_lon in ('N/A', None, ''):
        return []

    try:
        r_lat = float(str(router_lat).replace('°', '').strip())
        r_lon = float(str(router_lon).replace('°', '').strip())
    except (ValueError, TypeError):
        return []

    csv_file = _locate_csv_file(csv_path)
    if not csv_file:
        return []

    lat_min, lat_max = r_lat - 0.5, r_lat + 0.5
    lon_min, lon_max = r_lon - 0.5, r_lon + 0.5
    unique_poles = {}

    try:
        with open(csv_file, "r") as f:
            header_line = f.readline()
            if not header_line:
                return []

            headers = [h.strip().lower().strip('"\'') for h in _split_csv_row(header_line)]

            idx_lat = next((i for i, h in enumerate(headers) if h in ("lat", "latitude")), None)
            idx_lon = next((i for i, h in enumerate(headers) if h in ("lon", "long", "longitude", "lng")), None)
            idx_cell_id = next((i for i, h in enumerate(headers) if h == "cell_id"), None)
            idx_band = next((i for i, h in enumerate(headers) if h in ("band", "radio")), None)
            idx_sector_az = next((i for i, h in enumerate(headers) if h == "azimuth"), None)

            if idx_lat is None or idx_lon is None or idx_cell_id is None:
                return []

            for line in f:
                line = line.strip()
                if not line:
                    continue

                parts = _split_csv_row(line)
                if len(parts) <= max(idx_lat, idx_lon, idx_cell_id):
                    continue

                try:
                    t_lat = float(parts[idx_lat])
                    t_lon = float(parts[idx_lon])
                except (ValueError, TypeError):
                    continue

                if not (lat_min <= t_lat <= lat_max and lon_min <= t_lon <= lon_max):
                    continue

                cell_id = parts[idx_cell_id]
                if not cell_id or cell_id == "Unknown":
                    continue

                loc_key = (round(t_lat, 4), round(t_lon, 4))
                if loc_key in unique_poles:
                    continue

                dist, bearing = calculate_distance_and_azimuth(r_lat, r_lon, t_lat, t_lon)
                band = parts[idx_band] if idx_band is not None and idx_band < len(parts) else "LTE/5G"
                sector_az = parts[idx_sector_az] if idx_sector_az is not None and idx_sector_az < len(parts) else "N/A"

                unique_poles[loc_key] = {
                    "cell_id": cell_id,
                    "band": band,
                    "lat": round(t_lat, 5),
                    "lon": round(t_lon, 5),
                    "distance_mi": dist,
                    "bearing": bearing,
                    "direction": get_cardinal_direction(bearing),
                    "sector_azimuth": sector_az
                }

        sorted_poles = sorted(unique_poles.values(), key=lambda x: x["distance_mi"])
        return sorted_poles[:3]

    except Exception:
        return []


def find_serving_and_nearby_towers(router_lat, router_lon, live_cell_id, live_rsrp, live_rsrq, live_band, csv_path=None):
    """
    Matches the active Serving Cell ID against the CSV using header coordinates
    and appends the 3 closest distinct physical tower poles.
    """
    if router_lat in ('N/A', None, '') or router_lon in ('N/A', None, ''):
        return []

    try:
        r_lat = float(str(router_lat).replace('°', '').strip())
        r_lon = float(str(router_lon).replace('°', '').strip())
    except (ValueError, TypeError):
        return []

    csv_file = _locate_csv_file(csv_path)
    if not csv_file:
        return []

    clean_serving_id = str(live_cell_id).split()[0].strip() if live_cell_id else ""

    lat_min, lat_max = r_lat - 0.5, r_lat + 0.5
    lon_min, lon_max = r_lon - 0.5, r_lon + 0.5

    serving_match = None
    serving_loc_key = None
    nearby_poles = {}

    try:
        with open(csv_file, "r") as f:
            header_line = f.readline()
            if not header_line:
                return []

            headers = [h.strip().lower().strip('"\'') for h in _split_csv_row(header_line)]

            idx_lat = next((i for i, h in enumerate(headers) if h in ("lat", "latitude")), None)
            idx_lon = next((i for i, h in enumerate(headers) if h in ("lon", "long", "longitude", "lng")), None)
            idx_earfcn = next((i for i, h in enumerate(headers) if h in ("earfcndl", "earfcn")), None)
            idx_pci = next((i for i, h in enumerate(headers) if h in ("phy_cell_id", "pci")), None)
            idx_cell_id = next((i for i, h in enumerate(headers) if h == "cell_id"), None)
            idx_cell_name = next((i for i, h in enumerate(headers) if h in ("cell", "atoll_site_name", "site")), None)
            idx_band = next((i for i, h in enumerate(headers) if h in ("band", "radio")), None)
            idx_sector_az = next((i for i, h in enumerate(headers) if h == "azimuth"), None)

            if None in (idx_lat, idx_lon, idx_cell_id):
                return []

            for line in f:
                line = line.strip()
                if not line:
                    continue

                parts = _split_csv_row(line)
                if len(parts) <= max(idx_lat, idx_lon, idx_cell_id):
                    continue

                try:
                    t_lat = float(parts[idx_lat])
                    t_lon = float(parts[idx_lon])
                except (ValueError, TypeError):
                    continue

                if not (lat_min <= t_lat <= lat_max and lon_min <= t_lon <= lon_max):
                    continue

                c_id = str(parts[idx_cell_id]).strip()
                if not c_id or c_id == "Unknown":
                    continue

                dist, bearing = calculate_distance_and_azimuth(r_lat, r_lon, t_lat, t_lon)
                c_earfcn = parts[idx_earfcn] if idx_earfcn is not None and idx_earfcn < len(parts) else "N/A"
                c_pci = parts[idx_pci] if idx_pci is not None and idx_pci < len(parts) else "N/A"
                c_name = parts[idx_cell_name] if idx_cell_name is not None and idx_cell_name < len(parts) else "Unknown"
                c_band = parts[idx_band] if idx_band is not None and idx_band < len(parts) else "LTE/5G"
                sector_az = parts[idx_sector_az] if idx_sector_az is not None and idx_sector_az < len(parts) else "N/A"

                loc_key = (round(t_lat, 4), round(t_lon, 4))
                is_serving = (clean_serving_id and c_id == clean_serving_id)

                entry = {
                    "neighbor_type": "Serving" if is_serving else "CSV Nearby",
                    "live_rsrp": live_rsrp if is_serving else "N/A",
                    "live_rsrq": live_rsrq if is_serving else "N/A",
                    "earfcn": c_earfcn,
                    "pci": c_pci,
                    "cell_id": c_id,
                    "cell_name": c_name,
                    "band": live_band if is_serving and live_band != "N/A" else c_band,
                    "lat": round(t_lat, 5),
                    "lon": round(t_lon, 5),
                    "distance_mi": dist,
                    "bearing": bearing,
                    "direction": get_cardinal_direction(bearing),
                    "sector_azimuth": sector_az
                }

                if is_serving:
                    serving_match = entry
                    serving_loc_key = loc_key
                else:
                    if loc_key not in nearby_poles or dist < nearby_poles[loc_key]["distance_mi"]:
                        nearby_poles[loc_key] = entry

        if serving_loc_key and serving_loc_key in nearby_poles:
            del nearby_poles[serving_loc_key]

        results = []
        if serving_match:
            results.append(serving_match)

        sorted_nearby = sorted(nearby_poles.values(), key=lambda x: x["distance_mi"])
        results.extend(sorted_nearby[:3])
        return results

    except Exception as e:
        try:
            import cp
            cp.log(f"Mission Control tower match error: {e}")
        except ImportError:
            pass
        return []