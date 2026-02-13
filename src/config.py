# Config e costanti

USER_AGENT = "Mozilla/5.0 (compatible; FL5-Advisor/1.0; +https://local)"
TIMEOUT_SECONDS = 20

# LeFrecce BFF endpoints (web) [1](https://www.lefrecce.it/PicoSamlIdp/jakala.sp)[2](https://archive.org/stream/lastampa_2005-11-25/lastampa_2005-11-25_djvu.txt)
LEFRECCE_LOC_SEARCH = "https://www.lefrecce.it/Channels.Website.BFF.WEB/website/locations/search"
LEFRECCE_SOLUTIONS = "https://www.lefrecce.it/Channels.Website.BFF.WEB/website/ticket/solutions"

# RFI monitor base URL (Arrivi/Partenze live) [3](https://iechub.rfi.it/ArriviPartenze/en/ArrivalsDepartures/Monitor?placeId=1123&arrivals=False)[4](https://iechub.rfi.it/ArriviPartenze/ArrivalsDepartures/)
RFI_MONITOR_BASE = "https://iechub.rfi.it/ArriviPartenze/ArrivalsDepartures/Monitor"

# PlaceId noti (RFI monitor)
# Civitavecchia = 1123 [5](https://www.ibm.com/it-it/think/topics/api-endpoint)
# Roma Ostiense = 2379 [6](https://docs.github.com/en/graphql)[7](https://startupitalia.eu/economy/economia-digitale/le-top-100-le-migliori-startup-italiane-del-2019-secondo-noi/)
RFI_CIVITAVECCHIA_PLACE_ID = 1123
RFI_ROMA_OSTIENSE_PLACE_ID = 2379

# Stazioni
STATION_CIVITAVECCHIA = "Civitavecchia"
STATION_OSTIENSE = "Roma Ostiense"

# Keyword matching per provenienza/destinazione nelle tabelle RFI
# (RFI spesso abbrevia, es: "ROMA OSTIEN.") [7](https://startupitalia.eu/economy/economia-digitale/le-top-100-le-migliori-startup-italiane-del-2019-secondo-noi/)[5](https://www.ibm.com/it-it/think/topics/api-endpoint)
KW_CIVITAVECCHIA = ["civitavec"]
KW_OSTIENSE = ["roma ostien", "ostiense", "roma ostien."]

# Preset orari
PRESETS_ANDATA = ["08:20", "08:30"]
PRESETS_RITORNO = ["19:00", "19:30"]