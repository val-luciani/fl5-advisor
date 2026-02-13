import requests
from datetime import datetime
from zoneinfo import ZoneInfo

from .config import USER_AGENT, TIMEOUT_SECONDS

TZ = ZoneInfo("Europe/Rome")

def http_get_text(url: str) -> str:
    r = requests.get(
        url,
        headers={"User-Agent": USER_AGENT, "Accept-Language": "it-IT,it;q=0.9"},
        timeout=TIMEOUT_SECONDS,
    )
    r.raise_for_status()
    return r.text

def http_get_json(url: str):
    r = requests.get(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        timeout=TIMEOUT_SECONDS,
    )
    r.raise_for_status()
    return r.json()

def http_post_json(url: str, payload: dict):
    r = requests.post(
        url,
        json=payload,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json", "Content-Type": "application/json"},
        timeout=TIMEOUT_SECONDS,
    )
    r.raise_for_status()
    return r.json()

def iso_local(dt: datetime) -> str:
    """
    LeFrecce accetta stringhe ISO. Manteniamo un ISO "locale" senza Z.
    Se dt è timezone-aware, lo convertiamo prima in Europe/Rome.
    """
    if dt.tzinfo is not None:
        dt = dt.astimezone(TZ)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.000")

def ensure_aware_rome(dt: datetime) -> datetime:
    """
    Converte dt in timezone-aware Europe/Rome:
    - se naive: assegna TZ Europe/Rome
    - se aware: converte a Europe/Rome
    """
    if dt.tzinfo is None:
        return dt.replace(tzinfo=TZ)
    return dt.astimezone(TZ)

def parse_iso_to_rome(iso_str: str) -> datetime:
    """
    Parser robusto per ISO:
    - gestisce 'Z' convertendolo in '+00:00'
    - restituisce datetime timezone-aware in Europe/Rome
    """
    s = iso_str.replace("Z", "+00:00")
    dt = datetime.fromisoformat(s)
    return ensure_aware_rome(dt)
