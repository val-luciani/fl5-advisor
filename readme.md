# FL5 Advisor (Python-only)

Web app locale (Streamlit) che, dato un orario desiderato di arrivo a Roma Ostiense,
consiglia quale treno prendere da Civitavecchia con criterio "arriva entro",
stimando il ritardo come media degli ultimi 5 treni precedenti.

## Requisiti

- Python 3.10+ consigliato

## Setup

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
# source .venv/bin/activate

python -m pip install --upgrade pip
pip install -r requirements.txt
