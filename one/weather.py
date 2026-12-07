"""Free site weather for delivery and install risk, from Open-Meteo (no key, no account).
The project data has no site address, so the caller must give a place name or coordinates; nothing is assumed.
The thresholds below are stated assumptions, not standards: heavy rain 10 mm/day, gusts 60 km/h (crane and lift limits are
set by the operator and manufacturer), freezing 0 C minimum (concrete and grout). The result echoes them."""
import requests
THRESH = {"heavy_rain_mm_per_day": 10.0, "high_gust_kmh": 60.0, "freezing_c": 0.0}

def _get(url, params):
    r = requests.get(url, params=params, timeout=15); r.raise_for_status(); return r.json()

def site_weather(place=None, latitude=None, longitude=None, days=7):
    days = max(1, min(int(days or 7), 14)); src = []
    try:
        if latitude is None or longitude is None:
            if not place: return {"error": "give a place name or latitude and longitude", "needs_human": True, "confidence": 0}
            g = (_get("https://geocoding-api.open-meteo.com/v1/search", {"name": place, "count": 1}).get("results") or [])
            if not g: return {"error": f"could not find a place called '{place}'", "needs_human": True, "confidence": 0}
            latitude, longitude, place = g[0]["latitude"], g[0]["longitude"], f"{g[0]['name']}, {g[0].get('country', '')}"
        j = _get("https://api.open-meteo.com/v1/forecast", {"latitude": latitude, "longitude": longitude, "forecast_days": days, "timezone": "auto",
                 "daily": "precipitation_sum,wind_gusts_10m_max,temperature_2m_min,temperature_2m_max"})
    except Exception as e:
        return {"error": f"weather service unreachable or refused: {type(e).__name__}", "needs_human": True, "confidence": 0}
    d = j["daily"]; rows = []
    for i, day in enumerate(d["time"]):
        flags = []
        if (d["precipitation_sum"][i] or 0) >= THRESH["heavy_rain_mm_per_day"]: flags.append("heavy rain")
        if (d["wind_gusts_10m_max"][i] or 0) >= THRESH["high_gust_kmh"]: flags.append("high gusts")
        if d["temperature_2m_min"][i] is not None and d["temperature_2m_min"][i] <= THRESH["freezing_c"]: flags.append("freezing")
        rows.append({"date": day, "rain_mm": d["precipitation_sum"][i], "gust_kmh": d["wind_gusts_10m_max"][i], "min_c": d["temperature_2m_min"][i], "max_c": d["temperature_2m_max"][i], "flags": flags})
    return {"place": place, "latitude": latitude, "longitude": longitude, "days": rows, "flagged_days": [r["date"] for r in rows if r["flags"]],
            "thresholds_assumed": THRESH, "sources": [f"open-meteo.com forecast {latitude:.2f},{longitude:.2f}"], "confidence": 0.7, "needs_human": False,
            "note": "A weather forecast is a probability, not a schedule fact; use it to decide what to watch, not to move dates."}
