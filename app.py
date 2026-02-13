import re
import streamlit as st
import streamlit.components.v1 as components
from datetime import datetime, timedelta, date

from src.advisor import recommend_train
from src.utils import TZ, ensure_aware_rome
from src.config import PRESETS_ANDATA, PRESETS_RITORNO
from typing import Optional

st.set_page_config(page_title="FL5 Monitor", page_icon="🚆", layout="centered")

# -----------------------
# Session state
# -----------------------
if "mode" not in st.session_state:
    st.session_state.mode = "andata"
if "target_time_str" not in st.session_state:
    st.session_state.target_time_str = "08:30"
if "buffer_on" not in st.session_state:
    st.session_state.buffer_on = False
if "buffer_minutes" not in st.session_state:
    st.session_state.buffer_minutes = 5

TIME_RE = re.compile(r"^\d{1,2}:\d{2}$")

def normalize_hhmm(s: str) -> str:
    s = (s or "").strip()
    if not TIME_RE.match(s):
        raise ValueError("Formato orario non valido. Usa HH:MM (es. 08:30).")
    hh, mm = s.split(":")
    hh = int(hh); mm = int(mm)
    if hh < 0 or hh > 23 or mm < 0 or mm > 59:
        raise ValueError("Orario fuori range.")
    return f"{hh:02d}:{mm:02d}"

def build_target_dt(hhmm: str) -> datetime:
    """
    Logica: se target < now => domani.
    TZ: Europe/Rome.
    """
    hhmm = normalize_hhmm(hhmm)
    hh, mm = map(int, hhmm.split(":"))
    now = datetime.now(TZ)
    candidate = datetime.combine(date.today(), datetime.min.time(), tzinfo=TZ).replace(
        hour=hh, minute=mm, second=0, microsecond=0
    )
    if candidate < now:
        candidate = candidate + timedelta(days=1)
    return candidate

def set_preset(t: str):
    st.session_state.target_time_str = t
    st.rerun()

# -----------------------
# CSS + Link Infomobilità
# -----------------------
CSS = """
<style>
:root{
  --bg:#070B14;
  --panel:#0B1220;
  --stroke:rgba(255,255,255,.10);
  --txt:#E5E7EB;
  --muted:#9CA3AF;
  --green:#22C55E;
  --amber:#F59E0B;
  --red:#EF4444;
  --blue:#2563EB;
}

html, body, [data-testid="stAppViewContainer"] { background: var(--bg) !important; }

.block-container{ max-width: 560px; padding-top: 0.55rem; padding-bottom: 2.2rem; }

.toplink{
  font-size: 12px;
  text-align: right;
  margin-bottom: 8px;
}
.toplink a{
  color: #93C5FD;
  text-decoration: none;
}
.toplink a:hover{ text-decoration: underline; }

.shell{
  background: linear-gradient(180deg, rgba(11,18,32,1) 0%, rgba(7,11,20,1) 100%);
  border: 1px solid var(--stroke);
  border-radius: 22px;
  padding: 16px;
  box-shadow: 0 18px 45px rgba(0,0,0,.40);
}

.header{ text-align:center; color: var(--txt); margin-bottom: 10px; }
.header .t{ font-weight: 900; font-size: 18px; }
.header .s{ font-size: 12px; color: var(--muted); margin-top: 4px; }

.time-label{ color: var(--muted); font-size: 12px; margin-top: 10px; margin-bottom: 6px; }

/* Buttons */
.stButton > button{
  height: 48px !important;
  border-radius: 999px !important;
  font-weight: 900 !important;
  font-size: 15px !important;
}
.big-cta .stButton > button{
  height: 56px !important;
  border-radius: 16px !important;
  font-weight: 950 !important;
}

/* Huge time input (mobile-friendly) */
div[data-testid="stTextInputRootElement"] input,
div[data-testid="stTextInput"] input,
.stTextInput input{
  height: 78px !important;
  border-radius: 18px !important;
  font-size: 46px !important;
  font-weight: 950 !important;
  letter-spacing: .6px !important;
  padding-left: 16px !important;
  background: rgba(255,255,255,.03) !important;
  border: 1px solid rgba(255,255,255,.12) !important;
}

/* Presets */
.preset .stButton > button{
  height: 48px !important;
  border-radius: 16px !important;
}

/* Toggle/slider label */
.stToggle label, .stSlider label{ color: var(--muted) !important; }

@media (max-width: 420px){
  div[data-testid="stTextInputRootElement"] input,
  div[data-testid="stTextInput"] input,
  .stTextInput input{
    height: 72px !important;
    font-size: 42px !important;
  }
}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

# ✅ Link Infomobilità (corretto)
st.markdown(
    """
<div class="toplink">
  <a href="https://www.trenitalia.com/it/informazioni/Infomobilita/notizie-infomobilita.html"
     target="_blank" rel="noopener noreferrer">
    Notizie Infomobilità Trenitalia ↗
  </a>
</div>
""",
    unsafe_allow_html=True
)

# -----------------------
# Shell header
# -----------------------
mode = st.session_state.mode
route_label = "Civitavecchia → Roma Ostiense" if mode == "andata" else "Roma Ostiense → Civitavecchia"

st.markdown('<div class="shell">', unsafe_allow_html=True)
st.markdown(
    f"""
<div class="header">
  <div class="t">FL5 Monitor</div>
  <div class="s">{route_label}</div>
</div>
""",
    unsafe_allow_html=True
)

# Andata / Ritorno
c1, c2 = st.columns(2, gap="small")
with c1:
    if st.button("Andata", use_container_width=True, type="primary" if mode == "andata" else "secondary"):
        st.session_state.mode = "andata"
        st.rerun()
with c2:
    if st.button("Ritorno", use_container_width=True, type="primary" if mode == "ritorno" else "secondary"):
        st.session_state.mode = "ritorno"
        st.rerun()

st.markdown('<div class="time-label">Arrivo</div>', unsafe_allow_html=True)

# Input ora
target_time_str = st.text_input(label="", value=st.session_state.target_time_str, placeholder="HH:MM", key="time_input_text")
try:
    st.session_state.target_time_str = normalize_hhmm(target_time_str)
except Exception:
    pass

# Presets
presets = PRESETS_ANDATA if st.session_state.mode == "andata" else PRESETS_RITORNO
p1, p2 = st.columns(2, gap="small")
with p1:
    st.markdown('<div class="preset">', unsafe_allow_html=True)
    if st.button(presets[0], use_container_width=True):
        set_preset(presets[0])
    st.markdown('</div>', unsafe_allow_html=True)
with p2:
    st.markdown('<div class="preset">', unsafe_allow_html=True)
    if st.button(presets[1], use_container_width=True):
        set_preset(presets[1])
    st.markdown('</div>', unsafe_allow_html=True)

st.write("")

# Buffer (NO assignment to session_state after instantiation)
buffer_on = st.toggle("Attiva buffer", value=st.session_state.get("buffer_on", False), key="buffer_on")
if buffer_on:
    buffer_minutes = st.slider("Minuti di buffer", 0, 15, st.session_state.get("buffer_minutes", 5), key="buffer_minutes")
else:
    buffer_minutes = 0
    st.session_state["buffer_minutes"] = 0

window_hours = st.slider("Finestra di ricerca (ore prima del target)", 1, 5, 3)

st.markdown('<div class="big-cta">', unsafe_allow_html=True)
run = st.button("Trova miglior treno", type="primary", use_container_width=True)
st.markdown('</div>', unsafe_allow_html=True)

st.markdown('</div>', unsafe_allow_html=True)  # end shell

# -----------------------
# Render HTML cards (recommended + prev/next) with margin & delay colors
# -----------------------
def _fmt_duration(mins: int) -> str:
    h = mins // 60
    m = mins % 60
    return f"{h}h {m:02d}m" if h else f"{m} min"

def _delay_class(delay_min: int) -> str:
    # Colore ritardo stimato: 0-4 verde, 5-9 ambra, >=10 rosso
    if delay_min <= 4:
        return "ok"
    if delay_min <= 9:
        return "warn"
    return "bad"

def _margin_class(m: int) -> str:
    return "ok" if m >= 0 else "bad"

def render_cards(result: dict) -> str:
    rec = result["recommended"]
    prev_t = result.get("prev_train")
    next_t = result.get("next_train")
    stops = result.get("stops", [])

    target_dt = result["target_dt"]

    est_delay = int(result["estimated_delay_min"])
    delay_cls = _delay_class(est_delay)

    # margine per recommended
    margin_rec = int(result["margin_minutes"])
    sign_rec = "+" if margin_rec >= 0 else "−"
    margin_rec_cls = _margin_class(margin_rec)

    def margin_for_train(t: dict | None) -> Optional[int]:
        if not t:
            return None
        return round((target_dt - t["arr_pred"]).total_seconds() / 60)

    def render_stops():
        if not stops:
            return "<div class='muted'>Fermate non disponibili.</div>"
        li = []
        for s in stops:
            name = (s.get("name") or "").strip()
            tm = (s.get("time") or "").strip()
            right = f"<span class='stoptime'>{tm}</span>" if tm else ""
            li.append(f"<li><span class='dot'></span><span class='stopname'>{name}</span>{right}</li>")
        return f"<ul class='stops'>{''.join(li)}</ul>"

    def mini_card(title: str, t: dict | None) -> str:
        if not t:
            return f"""
            <div class="mini">
              <div class="miniTitle">{title}</div>
              <div class="muted">N/D</div>
            </div>
            """
        dep = t["dep_dt"].strftime("%H:%M")
        arr = t["arr_pred"].strftime("%H:%M")
        dur = _fmt_duration(int(t["duration_estimated_min"]))

        m = margin_for_train(t)
        if m is None:
            margin_badge = ""
        else:
            sgn = "+" if m >= 0 else "−"
            cls = _margin_class(m)
            margin_badge = f"<span class='pill {cls}'>{sgn}{abs(m)} min</span>"

        return f"""
        <div class="mini">
          <div class="miniHead">
            <div class="miniTitle">{title}</div>
            {margin_badge}
          </div>
          <div class="miniRow"><span class="miniK">Partenza</span><span class="miniV">{dep}</span></div>
          <div class="miniRow"><span class="miniK">Arrivo stimato</span><span class="miniV">{arr}</span></div>
          <div class="miniRow"><span class="miniK">Durata stimata</span><span class="miniV">{dur}</span></div>
        </div>
        """

    css = """
    <style>
    :root { --txt:#E5E7EB; --muted:#9CA3AF; --stroke:rgba(255,255,255,.10);
            --green:#22C55E; --amber:#F59E0B; --red:#EF4444; }
    body{ margin:0; padding:0; background:transparent; font-family: ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, Helvetica, Arial; }
    .wrap{ margin-top: 14px; }
    .card{
      background: linear-gradient(135deg, rgba(11,18,32,1) 0%, rgba(7,11,20,1) 100%);
      border: 1px solid var(--stroke);
      border-radius: 22px;
      padding: 16px;
      color: var(--txt);
      box-shadow: 0 18px 45px rgba(0,0,0,.40);
    }
    .top{ display:flex; justify-content:space-between; align-items:flex-start; gap:12px; }
    .depTime{ font-size: 52px; font-weight: 950; line-height:1; letter-spacing:.3px; }
    .sub{ margin-top:6px; font-size: 13px; color: var(--muted); }
    .train{ margin-top:3px; font-size: 13px; color: var(--muted); }
    .train b{ color: var(--txt); }

    .pill{
      font-size: 12px; font-weight: 950;
      padding: 7px 11px; border-radius: 999px;
      border: 1px solid rgba(255,255,255,.12);
      white-space: nowrap;
      display:inline-block;
    }
    .pill.ok{ background: rgba(34,197,94,.12); color: #86efac; border-color: rgba(34,197,94,.25); }
    .pill.warn{ background: rgba(245,158,11,.14); color: #fcd34d; border-color: rgba(245,158,11,.30); }
    .pill.bad{ background: rgba(239,68,68,.12); color: #fca5a5; border-color: rgba(239,68,68,.25); }

    .grid{ margin-top:12px; display:grid; grid-template-columns:1fr 1fr; gap:10px; }
    .box{ background: rgba(255,255,255,.03); border:1px solid rgba(255,255,255,.06); border-radius:16px; padding:10px 12px; }
    .k{ font-size:11px; color: var(--muted); }
    .v{ font-size:15px; font-weight: 900; margin-top:3px; }

    .sectionTitle{ margin-top:14px; font-size:12px; color: var(--muted); font-weight: 900; }
    .muted{ color: var(--muted); font-size:12px; margin-top:6px; }

    .stops{ list-style:none; padding-left:0; margin:8px 0 0 0; }
    .stops li{ display:flex; align-items:center; gap:10px; padding:8px 0; border-bottom:1px solid rgba(255,255,255,.06); font-size:13px; }
    .stops li:last-child{ border-bottom:none; }
    .dot{ width:10px; height:10px; border-radius:999px; background: rgba(255,255,255,.18); box-shadow:0 0 0 3px rgba(255,255,255,.06); flex:0 0 auto; }
    .stopname{ flex:1 1 auto; font-weight:800; }
    .stoptime{ flex:0 0 auto; color: var(--muted); font-weight: 900; }

    hr{ border:none; border-top:1px solid rgba(255,255,255,.10); margin:12px 0; }

    .compare{
      margin-top: 12px;
      display:grid;
      grid-template-columns: 1fr 1fr;
      gap: 10px;
    }
    .mini{
      background: linear-gradient(135deg, rgba(11,18,32,1) 0%, rgba(7,11,20,1) 100%);
      border: 1px solid rgba(255,255,255,.08);
      border-radius: 18px;
      padding: 12px;
      color: var(--txt);
    }
    .miniHead{ display:flex; justify-content:space-between; align-items:center; gap:10px; margin-bottom: 8px; }
    .miniTitle{ font-size:12px; color: var(--muted); font-weight: 900; }
    .miniRow{ display:flex; justify-content:space-between; gap: 10px; padding: 4px 0; }
    .miniK{ font-size:11px; color: var(--muted); }
    .miniV{ font-size:13px; font-weight: 900; }

    @media(max-width:420px){
      .depTime{ font-size: 46px; }
      .grid{ grid-template-columns:1fr; }
      .compare{ grid-template-columns: 1fr; }
    }
    </style>
    """

    dur_rec = _fmt_duration(int(rec["duration_estimated_min"]))
    platform = rec["platform_departure"] or "—"

    html = f"""
    {css}
    <div class="wrap">
      <div class="card">
        <div class="top">
          <div>
            <div class="depTime">{rec['dep_dt'].strftime('%H:%M')}</div>
            <div class="sub">{rec['dep_station']} → {rec['arr_station']}</div>
            <div class="train">Treno <b>{rec['train_category']} {rec['train_number']}</b></div>
          </div>
          <div class="pill {margin_rec_cls}">{sign_rec}{abs(margin_rec)} min</div>
        </div>

        <div class="grid">
          <div class="box">
            <div class="k">Arrivo stimato</div>
            <div class="v">{rec['arr_pred'].strftime('%H:%M')}</div>
          </div>
          <div class="box">
            <div class="k">Durata stimata</div>
            <div class="v">{dur_rec}</div>
          </div>
          <div class="box">
            <div class="k">Ritardo stimato</div>
            <div class="v"><span class="pill {delay_cls}">{est_delay} min</span></div>
          </div>
          <div class="box">
            <div class="k">Binario ({rec['dep_station']})</div>
            <div class="v">{platform}</div>
          </div>
        </div>

        <div class="sectionTitle">Fermate intermedie</div>
        {render_stops()}
      </div>

      <div class="compare">
        {mini_card("Treno precedente", prev_t)}
        {mini_card("Treno successivo", next_t)}
      </div>
    </div>
    """
    return html

# -----------------------
# Run
# -----------------------
if run:
    try:
        hhmm = normalize_hhmm(st.session_state.target_time_str)
        target_dt = build_target_dt(hhmm)
        departure_search_from = ensure_aware_rome(target_dt - timedelta(hours=window_hours))

        with st.spinner("Recupero soluzioni + confronto..."):
            result = recommend_train(
                mode=st.session_state.mode,
                target_dt=target_dt,
                departure_search_from=departure_search_from,
                buffer_minutes=buffer_minutes,
            )

        components.html(render_cards(result), height=1100, scrolling=True)

    except Exception as e:
        st.error(f"Errore: {e}")