import requests
from functools import lru_cache

VPIC_BASE = "https://vpic.nhtsa.dot.gov/api/vehicles"

@lru_cache(maxsize=1)
def list_makes():
    # All makes (huge list). Cached in memory.
    url = f"{VPIC_BASE}/getallmakes?format=json"
    r = requests.get(url, timeout=20)
    r.raise_for_status()
    data = r.json()
    # Normalize keys
    return sorted(
        [{"make_id": m["Make_ID"], "make_name": m["Make_Name"]} for m in data.get("Results", [])],
        key=lambda x: x["make_name"].lower()
    )

@lru_cache(maxsize=512)
def models_for_make(make_name: str):
    # Models by make
    make_name = (make_name or "").strip()
    if not make_name:
        return []
    url = f"{VPIC_BASE}/getmodelsformake/{make_name}?format=json"
    r = requests.get(url, timeout=20)
    r.raise_for_status()
    data = r.json()
    models = []
    for m in data.get("Results", []):
        # vPIC returns Make_Name and Model_Name
        models.append(m.get("Model_Name"))
    # Unique + sorted
    return sorted(list({x for x in models if x}), key=lambda s: s.lower())
