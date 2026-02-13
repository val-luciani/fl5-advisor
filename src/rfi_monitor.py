import re
import pandas as pd
from dataclasses import dataclass
from datetime import datetime, date, time as dtime
from typing import List, Optional, Dict

from .config import RFI_MONITOR_BASE
from .utils import http_get_text, TZ

@dataclass
class RfiRow:
    train: str
    direction: str   # Provenienza (arrivi) o Destinazione (partenze)
    time_dt: Optional[datetime]
    delay_min: Optional[int]
    platform: Optional[str]

def monitor_url(place_id: int, arrivals: bool) -> str:
    return f"{RFI_MONITOR_BASE}?placeId={place_id}&arrivals={'True' if arrivals else 'False'}"

def parse_delay_minutes(val) -> Optional[int]:
    """
    Parser ritardo RFI:
    - vuoto/NaN => None (sconosciuto, NON 0)
    - 'Cancellato' => None
    - numerico => minuti
    """
    if val is None:
        return None
    s = str(val).strip()
    if not s or s.lower() == "nan":
        return None
    if "cancell" in s.lower():
        return None
    digits = "".join(ch for ch in s if ch.isdigit())
    return int(digits) if digits else None

def parse_platform(val) -> Optional[str]:
    """
    Normalizza il binario:
    - None/NaN => None
    - numeri float tipo 4.0 => "4"
    - altri valori => stringa pulita
    """
    if val is None:
        return None

    # gestisci NaN di pandas/numpy
    try:
        import pandas as pd
        if pd.isna(val):
            return None
    except Exception:
        pass

    # se è numerico (float/int), normalizza
    if isinstance(val, (int,)):
        return str(val)

    if isinstance(val, (float,)):
        # 4.0 -> "4"
        if val.is_integer():
            return str(int(val))
        # 4.5 -> "4.5" (caso raro, ma non lo tronchiamo)
        return str(val)

    # altrimenti stringa
    s = str(val).strip()
    if not s or s.lower() == "nan":
        return None

    # caso: "4.0" stringa
    try:
        f = float(s.replace(",", "."))
        if f.is_integer():
            return str(int(f))
        return str(f)
    except Exception:
        return s

def parse_time_to_dt(base_date: date, val) -> Optional[datetime]:
    """
    Converte "HH:MM" o "HH.MM" in datetime timezone-aware Europe/Rome.
    """
    s = str(val).strip() if val is not None else ""
    if not s or s.lower() == "nan":
        return None
    s = s.replace(".", ":")
    try:
        hh, mm = map(int, s.split(":")[:2])
        return datetime.combine(base_date, dtime(hh, mm), tzinfo=TZ)
    except Exception:
        return None

def get_rows(place_id: int, arrivals: bool) -> List[RfiRow]:
    html = http_get_text(monitor_url(place_id, arrivals))
    tables = pd.read_html(html, flavor="bs4")
    if not tables:
        return []

    df = tables[0]
    df.columns = [str(c).strip() for c in df.columns]

    col_train = next((c for c in df.columns if c.lower() == "treno"), None)
    col_time  = next((c for c in df.columns if c.lower() == "orario"), None)
    col_delay = next((c for c in df.columns if c.lower() == "ritardo"), None)
    col_plat  = next((c for c in df.columns if c.lower() == "binario"), None)

    if arrivals:
        col_dir = next((c for c in df.columns if "proven" in c.lower()), None)
    else:
        col_dir = next((c for c in df.columns if "destin" in c.lower()), None)

    base = date.today()
    rows: List[RfiRow] = []

    for _, r in df.iterrows():
        train = str(r.get(col_train, "")).strip() if col_train else ""
        if not train or train.lower() == "nan":
            continue

        direction = str(r.get(col_dir, "")).strip() if col_dir else ""
        tdt = parse_time_to_dt(base, r.get(col_time, "")) if col_time else None
        dly = parse_delay_minutes(r.get(col_delay)) if col_delay else None
        plat = parse_platform(r.get(col_plat)) if col_plat else None

        rows.append(RfiRow(train=train, direction=direction, time_dt=tdt, delay_min=dly, platform=plat))

    return rows

# -----------------------------
# Estrazione "Fermate successive"
# -----------------------------
_STOP_BLOCK_RE_IT = re.compile(r"(?:Fermate successive\s*)?FERMA A:\s*(.+?)(?:\s+Informazioni|\s+PRIMA CLASSE|\s+ETRUSCHI LINE|\s+No Stop|\s*$)", re.IGNORECASE)
_STOP_BLOCK_RE_EN = re.compile(r"(?:Next stops\s*)?STOPS AT:\s*(.+?)(?:\s+Information|\s*$)", re.IGNORECASE)

def _html_to_text_compact(html: str) -> str:
    # stripping tags "alla buona" e compattazione spazi
    txt = re.sub(r"<script[\s\S]*?</script>", " ", html, flags=re.IGNORECASE)
    txt = re.sub(r"<style[\s\S]*?</style>", " ", txt, flags=re.IGNORECASE)
    txt = re.sub(r"<[^>]+>", " ", txt)
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt

def get_stops_for_train(place_id: int, arrivals: bool, train_number: str) -> List[Dict[str, str]]:
    """
    Estrae fermate dal monitor RFI (best effort).
    Strategia più robusta:
    - trova 'Treno {n}' o 'Train {n}'
    - prende una finestra fino al prossimo 'Treno' (o fine)
    - cerca 'FERMA A:' / 'STOPS AT:' e splitta su ' - '
    """
    html = http_get_text(monitor_url(place_id, arrivals))
    text = _html_to_text_compact(html)

    key_it = f"Treno {train_number}"
    key_en = f"Train {train_number}"

    low = text.lower()
    start = low.find(key_it.lower())
    if start < 0:
        start = low.find(key_en.lower())
    if start < 0:
        return []

    # fino al prossimo "Treno " dopo start (limita il contesto del treno giusto)
    next_train = low.find(" treno ", start + 1)
    if next_train < 0:
        next_train = start + 3000
    snippet = text[start: next_train]

    # Cerca blocco fermate
    m = _STOP_BLOCK_RE_IT.search(snippet) or _STOP_BLOCK_RE_EN.search(snippet)
    if not m:
        # fallback “grezzo”: prova a cercare FERMA A: e prendere fino a "Informazioni" o fine snippet
        idx = snippet.lower().find("ferma a:")
        if idx < 0:
            idx = snippet.lower().find("stops at:")
        if idx < 0:
            return []
        block = snippet[idx:]
        # taglia a una parola che spesso segue
        cut = block.lower().find(" informazioni")
        if cut > 0:
            block = block[:cut]
        # elimina prefisso
        block = re.sub(r"(?i).*?(ferma a:|stops at:)\s*", "", block).strip()
    else:
        block = m.group(1).strip()

    parts = [p.strip() for p in block.split(" - ") if p.strip()]
    out: List[Dict[str, str]] = []
    for p in parts:
        pm = re.match(r"^(.*?)\s*\((\d{1,2}[:.]\d{2})\)\s*$", p)
        if pm:
            name = pm.group(1).strip()
            t = pm.group(2).replace(".", ":")
            out.append({"name": name, "time": t})
        else:
            out.append({"name": p, "time": ""})
    return out