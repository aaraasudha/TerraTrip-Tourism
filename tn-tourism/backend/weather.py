from datetime import date, timedelta

import httpx
from fastapi import HTTPException


LOCATIONS = {
    "ooty": {"name": "Ooty", "latitude": 11.4102, "longitude": 76.6950},
    "kodai": {"name": "Kodaikanal", "latitude": 10.2381, "longitude": 77.4892},
    "yercaud": {"name": "Yercaud", "latitude": 11.7753, "longitude": 78.2090},
}
_WEATHER_CODES = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Rime fog", 51: "Light drizzle", 53: "Drizzle",
    55: "Dense drizzle", 61: "Slight rain", 63: "Rain", 65: "Heavy rain",
    71: "Slight snow", 73: "Snow", 75: "Heavy snow", 80: "Rain showers",
    81: "Rain showers", 82: "Heavy rain showers", 95: "Thunderstorm",
    96: "Thunderstorm with hail", 99: "Thunderstorm with hail",
}


async def forecast(destination, travel_date):
    key = destination.lower()
    if key not in LOCATIONS:
        raise HTTPException(status_code=404, detail="Weather is available for Ooty, Kodaikanal and Yercaud")
    target = date.fromisoformat(travel_date)
    today = date.today()
    if target > today + timedelta(days=15):
        raise HTTPException(status_code=422, detail="Weather forecast is available up to 15 days ahead")
    location = LOCATIONS[key]
    archive = target < today
    endpoint = "https://archive-api.open-meteo.com/v1/archive" if archive else "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": location["latitude"],
        "longitude": location["longitude"],
        "daily": "temperature_2m_max,temperature_2m_min,weather_code",
        "timezone": "Asia/Kolkata",
    }
    if archive:
        params["start_date"] = travel_date
        params["end_date"] = travel_date
    else:
        params["daily"] += ",precipitation_probability_max"
        params["forecast_days"] = (target - today).days + 1
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(endpoint, params=params)
            response.raise_for_status()
            payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(status_code=502, detail="Weather provider is unavailable") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("daily"), dict):
        raise HTTPException(status_code=502, detail="Weather provider returned an invalid response")
    daily = payload["daily"]
    dates = daily.get("time", [])
    if not isinstance(dates, list) or travel_date not in dates:
        raise HTTPException(status_code=502, detail="Weather provider returned no forecast for the selected date")
    index = dates.index(travel_date)
    try:
        code = (daily.get("weather_code") or [None])[index]
        minimum = (daily.get("temperature_2m_min") or [None])[index]
        maximum = (daily.get("temperature_2m_max") or [None])[index]
    except (IndexError, TypeError) as exc:
        raise HTTPException(status_code=502, detail="Weather provider returned incomplete data") from exc
    rain_values = daily.get("precipitation_probability_max")
    rain_probability = rain_values[index] if rain_values and index < len(rain_values) else None
    condition = _WEATHER_CODES.get(code, "Conditions unavailable")
    rainy = (rain_probability is not None and rain_probability >= 40) or code in {51, 53, 55, 61, 63, 65, 80, 81, 82, 95, 96, 99}
    return {
        "destination": location["name"],
        "date": travel_date,
        "temperature_c": {"min": minimum, "max": maximum},
        "condition": condition,
        "weather_code": code,
        "rain_probability": rain_probability,
        "activities": ["Indoor museums, tea experiences and local food"] if rainy
        else ["Viewpoints, gardens and outdoor sightseeing"],
        "rain_backup": ["Tea museum or tea factory", "Local museum", "Covered market and cafes"] if rainy else [],
    }
