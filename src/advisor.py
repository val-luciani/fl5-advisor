from datetime import datetime, timedelta
from statistics import mean
from typing import Dict, Any, Optional, List, Tuple

from .config import (
    RFI_ROMA_OSTIENSE_PLACE_ID,
    RFI_CIVITAVECCHIA_PLACE_ID,
    STATION_CIVITAVECCHIA,
    STATION_OSTIENSE,
    KW_CIVITAVECCHIA,
    KW_OSTIENSE,
)
from .lefrecce_client import location_id, regional_solutions
from .rfi_monitor import get_rows, get_stops_for_train
from .utils import parse_iso_to_rome, ensure_aware_rome


W_LIVE_DEFAULT = 0.7
W_HIST_DEFAULT = 0.3
MATCH_TIME_TOLERANCE_MIN = 10


def _match_any_kw(text: str, keywords: List[str]) -> bool:
    t = (text or "").lower()
    return any(k.lower() in t for k in keywords)

def _trim_stops_to_destination(stops: List[Dict[str, str]], dep_kw: List[str], arr_kw: List[str]) -> List[Dict[str, str]]:
    """
    Ritorna solo le fermate tra origine e destinazione.
    - rimuove eventuale voce di origine (se presente)
    - taglia la lista alla prima occorrenza della destinazione (inclusa)
    Se non trova la destinazione, ritorna la lista originale (ma senza l'origine duplicata).
    """
    if not stops:
        return []

    def norm(x: str) -> str:
        return (x or "").lower()

    def matches(name: str, kws: List[str]) -> bool:
        n = norm(name)
        return any(k.lower() in n for k in kws)

    # Copia pulita
    cleaned = []
    for s in stops:
        name = (s.get("name") or "").strip()
        if not name:
            continue
        cleaned.append({"name": name, "time": (s.get("time") or "").strip()})

    if not cleaned:
        return []

    # Se la prima fermata coincide con la stazione di partenza, rimuovila
    if matches(cleaned[0]["name"], dep_kw):
        cleaned = cleaned[1:]

    # Trova la prima fermata che matcha la destinazione e taglia fino lì (inclusa)
    cut_idx = None
    for i, s in enumerate(cleaned):
        if matches(s["name"], arr_kw):
            cut_idx = i
            break

    if cut_idx is None:
        # destinazione non trovata: ritorna comunque cleaned
        return cleaned

    return cleaned[:cut_idx + 1]


def estimate_delay_last5(target_dt: datetime, dest_place_id: int, origin_keywords: List[str]) -> Tuple[int, int]:
    """
    Media ritardi degli ultimi 5 treni precedenti (da monitor RFI ARRIVI sulla stazione di destinazione).
    Ritorna: (media_minuti, campioni_usati)
    """
    target_dt = ensure_aware_rome(target_dt)
    arrivals = get_rows(dest_place_id, arrivals=True)

    relevant = []
    for x in arrivals:
        if x.time_dt is None:
            continue
        if x.time_dt > target_dt:
            continue
        if x.delay_min is None:
            continue
        if _match_any_kw(x.direction, origin_keywords):
            relevant.append(x)

    relevant.sort(key=lambda z: z.time_dt)
    last5 = relevant[-5:]

    if not last5:
        return (0, 0)

    delays = [x.delay_min for x in last5 if x.delay_min is not None]
    if not delays:
        return (0, 0)

    return (round(mean(delays)), len(delays))


def _duration_minutes(dep_dt: datetime, arr_dt: datetime) -> int:
    return max(0, round((arr_dt - dep_dt).total_seconds() / 60))


def _weighted_delay(live: Optional[int], hist: Optional[int], w_live: float, w_hist: float) -> int:
    """
    Media pesata con priorità al live.
    - se live manca => usa hist
    - se hist manca => usa live
    - se entrambi mancano => 0
    """
    if live is None and hist is None:
        return 0
    if live is None:
        return int(hist)
    if hist is None:
        return int(live)
    return int(round(w_live * live + w_hist * hist))


def _find_live_delay_for_candidate(
    departures_rows,
    train_number: str,
    dep_dt: datetime,
    tolerance_min: int = MATCH_TIME_TOLERANCE_MIN
) -> Optional[int]:
    """
    Cerca il ritardo live dal tabellone PARTENZE RFI per un treno specifico.
    Match:
    - stesso numero treno
    - orario partenza vicino (± tolerance_min)
    """
    best = None
    best_delta = None
    for r in departures_rows:
        if str(r.train).strip() != str(train_number).strip():
            continue
        if r.time_dt is None:
            continue
        delta = abs((r.time_dt - dep_dt).total_seconds())
        if best is None or delta < best_delta:
            best = r
            best_delta = delta

    if best and best_delta is not None and best_delta <= tolerance_min * 60:
        return best.delay_min  # può essere None
    return None


def find_platform_departure(train_number: str, dep_dt: datetime, origin_place_id: int) -> Optional[str]:
    """
    Binario di PARTENZA nella stazione origin_place_id (monitor RFI partenze).
    """
    dep_dt = ensure_aware_rome(dep_dt)
    deps = get_rows(origin_place_id, arrivals=False)

    best = None
    best_delta = None
    for x in deps:
        if str(x.train).strip() != str(train_number).strip():
            continue
        if x.time_dt is None:
            continue
        delta = abs((x.time_dt - dep_dt).total_seconds())
        if best is None or delta < best_delta:
            best = x
            best_delta = delta

    if best and best_delta is not None and best_delta <= 10 * 60:
        return best.platform
    return None


def recommend_train(
    mode: str,
    target_dt: datetime,
    departure_search_from: datetime,
    buffer_minutes: int = 0,
    w_live: float = W_LIVE_DEFAULT,
    w_hist: float = W_HIST_DEFAULT,
) -> Dict[str, Any]:
    """
    Combina:
    - media ultimi 5 precedenti (RFI ARRIVI) +
    - ritardo live per ciascun candidato (RFI PARTENZE)
    usando media pesata: ritardo_predetto = w_live*live + w_hist*media5
    """
    target_dt = ensure_aware_rome(target_dt)
    departure_search_from = ensure_aware_rome(departure_search_from)
    target_effective_dt = target_dt - timedelta(minutes=buffer_minutes)

    if mode not in ("andata", "ritorno"):
        raise ValueError("mode deve essere 'andata' o 'ritorno'")

    if mode == "andata":
        dep_station = STATION_CIVITAVECCHIA
        arr_station = STATION_OSTIENSE
        origin_place_id = RFI_CIVITAVECCHIA_PLACE_ID
        dest_place_id = RFI_ROMA_OSTIENSE_PLACE_ID
        origin_keywords = KW_CIVITAVECCHIA
    else:
        dep_station = STATION_OSTIENSE
        arr_station = STATION_CIVITAVECCHIA
        origin_place_id = RFI_ROMA_OSTIENSE_PLACE_ID
        dest_place_id = RFI_CIVITAVECCHIA_PLACE_ID
        origin_keywords = KW_OSTIENSE

    # Soluzioni da LeFrecce (regional/no changes) [3](https://www.lefrecce.it/PicoSamlIdp/jakala.sp)[4](https://archive.org/stream/lastampa_2005-11-25/lastampa_2005-11-25_djvu.txt)
    dep_id = location_id(dep_station)
    arr_id = location_id(arr_station)
    sols = regional_solutions(dep_id, arr_id, departure_search_from, limit=90)
    if not sols:
        raise RuntimeError("Nessun treno regionale trovato nella finestra selezionata.")

    # Media ritardi ultimi 5 (RFI ARRIVI) [1](https://iechub.rfi.it/ArriviPartenze/ArrivalsDepartures/)[2](https://iechub.rfi.it/ArriviPartenze/en/ArrivalsDepartures/Monitor?placeId=1123&arrivals=False)
    hist_delay_mean, samples = estimate_delay_last5(target_dt, dest_place_id=dest_place_id, origin_keywords=origin_keywords)
    hist_delay_opt: Optional[int] = hist_delay_mean if samples > 0 else None

    # Ritardi live: leggiamo UNA volta la lista partenze della stazione origine (RFI PARTENZE) [1](https://iechub.rfi.it/ArriviPartenze/ArrivalsDepartures/)[2](https://iechub.rfi.it/ArriviPartenze/en/ArrivalsDepartures/Monitor?placeId=1123&arrivals=False)
    origin_departures = get_rows(origin_place_id, arrivals=False)

    candidates = []
    for s in sols:
        dep_iso = s.get("dep_time_iso")
        arr_iso = s.get("arr_time_iso")
        if not dep_iso or not arr_iso:
            continue

        dep_dt = parse_iso_to_rome(dep_iso)
        arr_dt = parse_iso_to_rome(arr_iso)

        live_delay = _find_live_delay_for_candidate(origin_departures, s["train_number"], dep_dt)
        pred_delay = _weighted_delay(live_delay, hist_delay_opt, w_live=w_live, w_hist=w_hist)

        arr_pred = arr_dt + timedelta(minutes=pred_delay)
        dur_pred = _duration_minutes(dep_dt, arr_pred)

        candidates.append({
            "train_number": s["train_number"],
            "train_category": s["train_category"],
            "dep_dt": dep_dt,
            "arr_dt": arr_dt,
            "arr_pred": arr_pred,
            "duration_estimated_min": dur_pred,
            "live_delay_min": live_delay,
            "pred_delay_min": pred_delay,
        })

    if not candidates:
        raise RuntimeError("Soluzioni trovate ma non parsabili (orari mancanti).")

    candidates.sort(key=lambda x: x["dep_dt"])

    # criterio arriva-entro (ora basato su arr_pred con ritardo pesato)
    within = [c for c in candidates if c["arr_pred"] <= target_effective_dt]
    if within:
        rec = max(within, key=lambda x: x["dep_dt"])
    else:
        rec = min(candidates, key=lambda x: abs((x["arr_pred"] - target_effective_dt).total_seconds()))

    # prev/next
    rec_idx = next((i for i, c in enumerate(candidates) if c["train_number"] == rec["train_number"] and c["dep_dt"] == rec["dep_dt"]), None)
    prev_c = candidates[rec_idx - 1] if rec_idx is not None and rec_idx - 1 >= 0 else None
    next_c = candidates[rec_idx + 1] if rec_idx is not None and rec_idx + 1 < len(candidates) else None

    platform = find_platform_departure(rec["train_number"], rec["dep_dt"], origin_place_id=origin_place_id)

    # Fermate (best effort dal monitor RFI; il monitor spesso include molte fermate successive) [1](https://iechub.rfi.it/ArriviPartenze/ArrivalsDepartures/)[2](https://www.ibm.com/it-it/think/topics/api-endpoint)[3](https://startupitalia.eu/economy/economia-digitale/le-top-100-le-migliori-startup-italiane-del-2019-secondo-noi/)
    stops = get_stops_for_train(origin_place_id, arrivals=False, train_number=rec["train_number"])
    if not stops:
        stops = get_stops_for_train(dest_place_id, arrivals=True, train_number=rec["train_number"])

    # Taglia fermate oltre la destinazione (es. oltre Roma Ostiense o oltre Civitavecchia)
    if mode == "andata":
        dep_kw = KW_CIVITAVECCHIA
        arr_kw = KW_OSTIENSE
    else:
        dep_kw = KW_OSTIENSE
        arr_kw = KW_CIVITAVECCHIA

    stops = _trim_stops_to_destination(stops, dep_kw=dep_kw, arr_kw=arr_kw)

    margin_minutes = round((target_dt - rec["arr_pred"]).total_seconds() / 60)

    def pack_neighbor(x: Optional[dict]) -> Optional[dict]:
        if not x:
            return None
        return {
            "train_number": x["train_number"],
            "train_category": x["train_category"],
            "dep_station": dep_station,
            "arr_station": arr_station,
            "dep_dt": x["dep_dt"],
            "arr_pred": x["arr_pred"],
            "duration_estimated_min": x["duration_estimated_min"],
            "pred_delay_min": x["pred_delay_min"],
            "live_delay_min": x["live_delay_min"],
        }

    return {
        # per UI
        "estimated_delay_min": rec["pred_delay_min"],     # ✅ ora è il ritardo pesato del consigliato
        "hist_delay_mean_min": hist_delay_mean,
        "live_delay_min": rec["live_delay_min"],
        "weights": {"w_live": w_live, "w_hist": w_hist},
        "samples_used": samples,

        "target_dt": target_dt,
        "target_effective_dt": target_effective_dt,
        "margin_minutes": margin_minutes,

        "recommended": {
            "train_number": rec["train_number"],
            "train_category": rec["train_category"],
            "dep_station": dep_station,
            "arr_station": arr_station,
            "dep_dt": rec["dep_dt"],
            "arr_dt": rec["arr_dt"],
            "arr_pred": rec["arr_pred"],
            "duration_estimated_min": rec["duration_estimated_min"],
            "platform_departure": platform,
        },
        "prev_train": pack_neighbor(prev_c),
        "next_train": pack_neighbor(next_c),
        "stops": stops,
    }