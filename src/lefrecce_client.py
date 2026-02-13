from datetime import datetime
from typing import List, Dict
import requests

from .config import LEFRECCE_LOC_SEARCH, LEFRECCE_SOLUTIONS
from .utils import http_get_json, http_post_json, iso_local

def location_id(station_name: str) -> int:
    url = f"{LEFRECCE_LOC_SEARCH}?name={requests.utils.quote(station_name)}&limit=1"
    data = http_get_json(url)
    if not data:
        raise RuntimeError(f"Stazione non trovata: {station_name}")
    return int(data[0]["id"])

def regional_solutions(
    departure_location_id: int,
    arrival_location_id: int,
    departure_time_from: datetime,
    limit: int = 40
) -> List[Dict]:
    """
    Ritorna soluzioni Regionali (no changes) in una finestra che parte da departure_time_from.
    """
    payload = {
        "departureLocationId": departure_location_id,
        "arrivalLocationId": arrival_location_id,
        "departureTime": iso_local(departure_time_from),
        "adults": 1,
        "children": 0,
        "criteria": {
            "frecceOnly": False,
            "regionalOnly": True,
            "intercityOnly": False,
            "tourismOnly": False,
            "noChanges": True,
            "order": "ARRIVAL_DATE",
            "offset": 0,
            "limit": limit,
        },
        "advancedSearchRequest": {"bestFare": False, "bikeFilter": False},
    }

    data = http_post_json(LEFRECCE_SOLUTIONS, payload)
    out = []
    for item in data.get("solutions", []):
        sol = item.get("solution", {})
        nodes = sol.get("nodes", [])
        if not nodes:
            continue

        train = nodes[0].get("train", {})
        category = (train.get("trainCategory") or "")
        category_l = category.lower()

        if "regionale" not in category_l:
            continue

        out.append({
            "solution_id": sol.get("id"),
            "train_number": str(train.get("name", "")).strip(),
            "train_category": category.strip(),
            "dep_time_iso": sol.get("departureTime"),
            "arr_time_iso": sol.get("arrivalTime"),
        })

    return out