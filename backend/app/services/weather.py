"""OpenWeather API client.

Wraps the two free-tier endpoints the project needs:

* ``/weather``   - current conditions
* ``/forecast``  - 3-hourly forecast for 5 days (used for the spread outlook)
* ``/geo/1.0``   - place-name to coordinates

Responses are cached in-process for ``weather_cache_seconds`` so that repeated
dashboard refreshes do not burn through the free-tier request quota.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from statistics import mean
from typing import Any, Dict, List, Optional, Tuple

import httpx

from ..core.config import settings

logger = logging.getLogger("cropdoc.weather")


class WeatherUnavailable(RuntimeError):
    """Raised when weather data cannot be fetched (no key, network, bad place)."""


@dataclass
class CachedResponse:
    payload: Any
    stored_at: float = field(default_factory=time.monotonic)

    def is_fresh(self, ttl_seconds: int) -> bool:
        return (time.monotonic() - self.stored_at) < ttl_seconds


class WeatherService:
    """Async OpenWeather client with a small TTL cache."""

    def __init__(self) -> None:
        self._cache: Dict[str, CachedResponse] = {}
        self._lock = asyncio.Lock()

    @property
    def enabled(self) -> bool:
        return settings.weather_enabled

    def _require_key(self) -> str:
        key = settings.openweather_api_key.strip()
        if not key:
            raise WeatherUnavailable(
                "OpenWeather API key is not configured. Set OPENWEATHER_API_KEY in backend/.env "
                "(get a free key at https://openweathermap.org/api)."
            )
        return key

    async def _get(self, url: str, params: Dict[str, Any], cache_key: str) -> Any:
        async with self._lock:
            cached = self._cache.get(cache_key)
            if cached and cached.is_fresh(settings.weather_cache_seconds):
                return cached.payload

        try:
            async with httpx.AsyncClient(timeout=settings.weather_timeout_seconds) as client:
                response = await client.get(url, params=params)
        except httpx.RequestError as exc:
            raise WeatherUnavailable(f"Could not reach the weather service: {exc}") from exc

        if response.status_code == 401:
            raise WeatherUnavailable("OpenWeather rejected the API key (401). Check OPENWEATHER_API_KEY.")
        if response.status_code == 404:
            raise WeatherUnavailable("Location not found. Try 'City,CountryCode' - for example 'Chandigarh,IN'.")
        if response.status_code == 429:
            raise WeatherUnavailable("OpenWeather rate limit reached. Try again in a few minutes.")
        if response.status_code >= 400:
            raise WeatherUnavailable(f"Weather service error {response.status_code}: {response.text[:200]}")

        payload = response.json()
        async with self._lock:
            self._cache[cache_key] = CachedResponse(payload)
        return payload

    # -- geocoding -----------------------------------------------------------------------
    async def geocode(self, place: str) -> Tuple[float, float, str]:
        """Place name -> ``(lat, lon, resolved_name)``."""
        key = self._require_key()
        payload = await self._get(
            f"{settings.openweather_geo_url}/direct",
            {"q": place, "limit": 1, "appid": key},
            cache_key=f"geo:{place.lower()}",
        )
        if not payload:
            raise WeatherUnavailable(
                f"Could not find '{place}'. Try 'City,CountryCode' - for example 'Ludhiana,IN'."
            )
        first = payload[0]
        name = ", ".join(part for part in [first.get("name"), first.get("state"), first.get("country")] if part)
        return float(first["lat"]), float(first["lon"]), name

    # -- current -------------------------------------------------------------------------
    async def current(self, lat: float, lon: float) -> Dict[str, Any]:
        key = self._require_key()
        payload = await self._get(
            f"{settings.openweather_base_url}/weather",
            {"lat": lat, "lon": lon, "appid": key, "units": settings.weather_units},
            cache_key=f"cur:{lat:.3f},{lon:.3f}",
        )
        return self._normalise_current(payload)

    # -- forecast ------------------------------------------------------------------------
    async def forecast(self, lat: float, lon: float) -> List[Dict[str, Any]]:
        key = self._require_key()
        payload = await self._get(
            f"{settings.openweather_base_url}/forecast",
            {"lat": lat, "lon": lon, "appid": key, "units": settings.weather_units},
            cache_key=f"fc:{lat:.3f},{lon:.3f}",
        )
        utc_offset = int((payload.get("city") or {}).get("timezone") or 0)
        return [self._normalise_slot(slot, utc_offset) for slot in payload.get("list", [])]

    # -- normalisation -------------------------------------------------------------------
    @staticmethod
    def _normalise_current(payload: Dict[str, Any]) -> Dict[str, Any]:
        main = payload.get("main", {})
        weather = (payload.get("weather") or [{}])[0]
        wind = payload.get("wind", {})
        rain = payload.get("rain", {}) or {}
        clouds = payload.get("clouds", {})
        return {
            "observed_at": payload.get("dt"),
            "location": payload.get("name"),
            "country": (payload.get("sys") or {}).get("country"),
            "temperature_c": main.get("temp"),
            "feels_like_c": main.get("feels_like"),
            "temp_min_c": main.get("temp_min"),
            "temp_max_c": main.get("temp_max"),
            "humidity_pct": main.get("humidity"),
            "pressure_hpa": main.get("pressure"),
            "wind_speed_ms": wind.get("speed"),
            "wind_deg": wind.get("deg"),
            "cloud_cover_pct": clouds.get("all"),
            "rain_1h_mm": rain.get("1h", 0.0),
            "rain_3h_mm": rain.get("3h", 0.0),
            "condition": weather.get("main"),
            "description": weather.get("description"),
            "icon": weather.get("icon"),
            "sunrise": (payload.get("sys") or {}).get("sunrise"),
            "sunset": (payload.get("sys") or {}).get("sunset"),
        }

    @staticmethod
    def _normalise_slot(slot: Dict[str, Any], utc_offset_seconds: int = 0) -> Dict[str, Any]:
        main = slot.get("main", {})
        weather = (slot.get("weather") or [{}])[0]
        wind = slot.get("wind", {})
        rain = slot.get("rain", {}) or {}
        timestamp = slot.get("dt")
        return {
            "timestamp": timestamp,
            "datetime_text": slot.get("dt_txt"),
            # Calendar day at the forecast location, so "Tuesday" means the farmer's Tuesday.
            "local_date": (
                datetime.fromtimestamp(timestamp + utc_offset_seconds, tz=timezone.utc).date().isoformat()
                if timestamp is not None
                else None
            ),
            "temperature_c": main.get("temp"),
            "humidity_pct": main.get("humidity"),
            "wind_speed_ms": wind.get("speed"),
            "cloud_cover_pct": (slot.get("clouds") or {}).get("all"),
            "rain_3h_mm": rain.get("3h", 0.0),
            "pop": slot.get("pop", 0.0),  # probability of precipitation
            "condition": weather.get("main"),
            "description": weather.get("description"),
            "icon": weather.get("icon"),
        }

    # -- convenience ---------------------------------------------------------------------
    async def bundle(
        self,
        place: Optional[str] = None,
        lat: Optional[float] = None,
        lon: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Resolve a location and fetch current + forecast in one call."""
        if lat is None or lon is None:
            if not place:
                raise WeatherUnavailable("Provide either a place name or latitude/longitude.")
            lat, lon, resolved = await self.geocode(place)
        else:
            resolved = f"{lat:.3f}, {lon:.3f}"

        current, forecast = await asyncio.gather(self.current(lat, lon), self.forecast(lat, lon))
        return {
            "location": {"name": resolved, "lat": lat, "lon": lon},
            "current": current,
            "forecast": forecast,
            "daily": summarise_daily(forecast),
        }


def summarise_daily(forecast: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Collapse the 3-hourly slots into per-day summaries for the 5-day outlook."""
    by_day: Dict[str, List[Dict[str, Any]]] = {}
    for slot in forecast:
        day = slot.get("local_date")
        if day is None:
            timestamp = slot.get("timestamp")
            if timestamp is None:
                continue
            day = datetime.fromtimestamp(timestamp, tz=timezone.utc).date().isoformat()
        by_day.setdefault(day, []).append(slot)

    summaries: List[Dict[str, Any]] = []
    for day, slots in sorted(by_day.items()):
        temperatures = [s["temperature_c"] for s in slots if s.get("temperature_c") is not None]
        humidities = [s["humidity_pct"] for s in slots if s.get("humidity_pct") is not None]
        winds = [s["wind_speed_ms"] for s in slots if s.get("wind_speed_ms") is not None]
        rains = [s.get("rain_3h_mm") or 0.0 for s in slots]
        pops = [s.get("pop") or 0.0 for s in slots]
        conditions = [s.get("condition") for s in slots if s.get("condition")]

        summaries.append(
            {
                "date": day,
                "temp_min_c": round(min(temperatures), 1) if temperatures else None,
                "temp_max_c": round(max(temperatures), 1) if temperatures else None,
                "temp_avg_c": round(mean(temperatures), 1) if temperatures else None,
                "humidity_avg_pct": round(mean(humidities), 1) if humidities else None,
                "humidity_max_pct": round(max(humidities), 1) if humidities else None,
                "wind_avg_ms": round(mean(winds), 1) if winds else None,
                "rain_total_mm": round(sum(rains), 2),
                "max_pop": round(max(pops), 2) if pops else 0.0,
                "condition": max(set(conditions), key=conditions.count) if conditions else None,
                "icon": slots[len(slots) // 2].get("icon"),
                "slots": len(slots),
            }
        )
    return summaries


#: Module-level singleton so the cache is shared across requests.
weather_service = WeatherService()
