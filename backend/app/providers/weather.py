"""分开当前天气与活动时刻，缺少对应预报时不拿其他时段补值。"""

import asyncio
import math
from datetime import date, datetime, time
from time import monotonic

import httpx

from app.engine.rules import SHANGHAI
from app.schemas.intent import WeatherPoint, WeatherSnapshot

from .observations import WeatherObservation
from .transport import private_request, provider_client

FIELDS = ("temperature_2m", "apparent_temperature", "precipitation_probability", "weather_code")
WEATHER_ERRORS = (TimeoutError, httpx.HTTPError, OSError, ValueError, TypeError, KeyError,
                  IndexError, AttributeError, OverflowError)
LOCATION = {"latitude": 31.98, "longitude": 118.76, "timezone": "Asia/Shanghai"}


def _description(code: int | None) -> str | None:
    if code in (0, 1, 2, 3):
        return ("晴", "大部晴朗", "多云", "阴")[code]
    if code in (45, 48):
        return "雾"
    if code in (71, 73, 75, 77, 85, 86):
        return "雪"
    if code in (95, 96, 99):
        return "雷雨"
    if code in (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82):
        return "雨"
    return None


def _point(raw: dict) -> WeatherPoint:
    stamp = datetime.fromisoformat(raw["time"])
    stamp = stamp.astimezone(SHANGHAI) if stamp.tzinfo else stamp.replace(tzinfo=SHANGHAI)
    point = WeatherPoint(time=stamp, **{key: raw.get(key) for key in FIELDS})
    point.description = _description(point.weather_code)
    return point


def _hourly_points(data: dict) -> list[WeatherPoint]:
    hours = data.get("hourly", {})
    hourly = []
    for i, stamp in enumerate(hours.get("time", [])):
        readings = {k: hours[k][i] for k in FIELDS if i < len(hours.get(k, []))}
        hourly.append(_point({"time": stamp, **readings}))
    return hourly


def _parse_meteo(data: dict, event_at: datetime, hourly: list[WeatherPoint]) -> WeatherSnapshot:
    current = _point(data["current"])
    slot = event_at.astimezone(SHANGHAI).replace(minute=0, second=0, microsecond=0)
    event = next((p for p in hourly if p.time == slot and p.temperature_2m is not None), None)
    if current.temperature_2m is None and event is None:
        raise ValueError("WEATHER_UNAVAILABLE")
    complete = event is None or all(getattr(p, k) is not None for p in (current, event) for k in FIELDS)
    return WeatherSnapshot(**current.model_dump(), hourly=hourly, event=event,
                           source="open_meteo", status="ok" if complete else "degraded")


def _wttr_description(current: dict) -> str:
    localized = current.get("lang_zh") or current.get("lang_zh-cn")
    if localized and localized[0].get("value"):
        return localized[0]["value"].strip()
    # wttr 的代码与 WMO 编码不同，不写入 weather_code。
    code = str(current.get("weatherCode", ""))
    labels = {"113": "晴", "116": "局部多云", "119": "多云", "122": "阴",
              "143": "薄雾", "248": "雾", "260": "冻雾", "296": "小雨", "302": "中雨",
              "308": "大雨", "176": "局部有雨", "200": "雷雨", "386": "雷阵雨", "389": "雷阵雨"}
    if code in labels:
        return labels[code]
    text = (current.get("weatherDesc") or [{}])[0].get("value", "").strip().lower()
    for word, label in (("thunder", "雷雨"), ("snow", "雪"), ("sleet", "雨夹雪"), ("drizzle", "毛毛雨"),
                        ("rain", "雨"), ("mist", "薄雾"), ("fog", "雾"), ("overcast", "阴"),
                        ("cloud", "多云"), ("clear", "晴"), ("sun", "晴")):
        if word in text:
            return label
    return "天气状况待确认"


def _parse_wttr(data: dict) -> WeatherSnapshot:
    current = data["current_condition"][0]
    stamp = datetime.now(SHANGHAI)
    if current.get("localObsDateTime"):
        try:
            stamp = datetime.strptime(current["localObsDateTime"], "%Y-%m-%d %I:%M %p").replace(tzinfo=SHANGHAI)
        except ValueError:
            pass
    rain = current.get("chanceofrain")
    if rain in (None, ""):
        # j1 在三小时分段里提供概率。precipMM 为降水量，不能代替概率。
        for day in data.get("weather") or []:
            if day.get("date", stamp.date().isoformat()) != stamp.date().isoformat():
                continue
            for hour in day.get("hourly") or []:
                start = int(hour.get("time", stamp.hour * 100)) // 100
                if start <= stamp.hour < start + 3:
                    rain = hour.get("chanceofrain")
                    break
    feels = current.get("FeelsLikeC")
    return WeatherSnapshot(source="wttr", status="ok", time=stamp, temperature_2m=float(current["temp_C"]),
                           apparent_temperature=None if feels == "" else feels,
                           precipitation_probability=None if rain in (None, "") else rain,
                           description=_wttr_description(current))


def event_observation(snapshot: WeatherSnapshot) -> WeatherObservation:
    point = snapshot.event
    if point is None:
        if snapshot.status == "disabled":
            return WeatherObservation(status="disabled")
        if snapshot.temperature_2m is not None:
            return WeatherObservation(status="ok", reason="FORECAST_OUT_OF_RANGE")
        return WeatherObservation(status="unavailable", reason="WEATHER_UNAVAILABLE")
    return WeatherObservation(status=snapshot.status, air_temperature=point.temperature_2m,
                              apparent_temperature=point.apparent_temperature,
                              precipitation_probability=point.precipitation_probability,
                              description=point.description)


class WeatherProvider:
    def __init__(self, api_key: str, *, open_meteo_enabled: bool = False):
        self.api_key = api_key.strip()
        self.open_meteo_enabled = open_meteo_enabled
        # 固定软件谷坐标，缓存原始响应和解析过的小时序列，每次按请求时刻重新选择 event。
        self._cache: tuple[float, dict, list[WeatherPoint]] | None = None
        self._lock = asyncio.Lock()

    async def snapshot(self, event_at: datetime) -> WeatherSnapshot:
        if self.open_meteo_enabled:
            result = await self._public_weather(event_at)
            if result.status != "unavailable" or not self.api_key:
                return result
        if self.api_key:
            daily = await self._amap(event_at.astimezone(SHANGHAI).date())
            point = WeatherPoint(temperature_2m=daily.air_temperature, description=daily.description)
            # 高德日预报不占用顶部的“此刻”字段。
            return WeatherSnapshot(source="amap", status=daily.status,
                                   event=point if daily.status in ("ok", "degraded") else None)
        return WeatherSnapshot(status="disabled")

    async def _meteo(self, event_at: datetime) -> WeatherSnapshot:
        async with self._lock:
            if self._cache and self._cache[0] > monotonic():
                return _parse_meteo(self._cache[1], event_at, self._cache[2])
            fields = ",".join(FIELDS)
            with private_request():
                async with provider_client(6, trust_env=False) as client, asyncio.timeout(6):
                    response = await client.get("https://api.open-meteo.com/v1/forecast", params={
                        **LOCATION, "current": fields, "hourly": fields, "forecast_days": 14,
                    })
                    response.raise_for_status()
                    data = response.json()
            hourly = _hourly_points(data)
            result = _parse_meteo(data, event_at, hourly)
            if result.temperature_2m is not None:
                self._cache = (monotonic() + 900, data, hourly)
            return result

    async def _public_weather(self, event_at: datetime) -> WeatherSnapshot:
        try:
            async with asyncio.timeout(10):
                for _ in range(2):
                    try:
                        return await self._meteo(event_at)
                    except WEATHER_ERRORS:
                        continue
        except TimeoutError:
            pass
        try:
            with private_request():
                async with provider_client(5, trust_env=False) as client, asyncio.timeout(5):
                    response = await client.get("https://wttr.in/Nanjing", params={"format": "j1"})
                    response.raise_for_status()
                    return _parse_wttr(response.json())
        except WEATHER_ERRORS:
            return WeatherSnapshot(source="open_meteo", status="unavailable")

    async def forecast(self, event_date: date | datetime) -> WeatherObservation:
        instant = (event_date if isinstance(event_date, datetime)
                   else datetime.combine(event_date, time(12), SHANGHAI))
        if self.api_key and not self.open_meteo_enabled:
            return await self._amap(instant.astimezone(SHANGHAI).date())
        return event_observation(await self.snapshot(instant))

    async def _amap(self, event_date: date) -> WeatherObservation:
        try:
            with private_request():
                async with asyncio.timeout(5), httpx.AsyncClient(timeout=5) as client:
                    response = await client.get(
                        "https://restapi.amap.com/v3/weather/weatherInfo",
                        params={"key": self.api_key, "city": "320100", "extensions": "all"},
                    )
                    response.raise_for_status()
                    data = response.json()
            if data.get("status") != "1" or not data.get("forecasts"):
                raise ValueError()
            casts = data["forecasts"][0]["casts"]
            if not isinstance(casts, list) or not casts or not all(
                isinstance(x, dict) and isinstance(x.get("date"), str) for x in casts
            ):
                raise ValueError()
            selected = next((x for x in casts if x["date"] == event_date.isoformat()), None)
            if selected is None:
                return WeatherObservation(status="unavailable", reason="FORECAST_OUT_OF_RANGE")
            raw = selected.get("daytemp")
            temperature = float(raw) if raw not in (None, "") else None
            if temperature is not None and (not math.isfinite(temperature) or not -80 <= temperature <= 60):
                raise ValueError()
            description = selected.get("dayweather")
            if description is not None and (not isinstance(description, str) or len(description) > 30):
                raise ValueError()
            if temperature is None and not description:
                raise ValueError()
            return WeatherObservation(status="ok" if temperature is not None else "degraded",
                                      air_temperature=temperature, description=description or None)
        except WEATHER_ERRORS:
            return WeatherObservation(status="unavailable", reason="WEATHER_UNAVAILABLE")
