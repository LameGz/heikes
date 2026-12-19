"""按场合、温区与降水信号生成建议。"""

from bisect import bisect_right

from app.providers.observations import WeatherObservation
from app.schemas.base import Purpose
from app.schemas.policy import WearData


def packing(purpose: Purpose, wear: WearData) -> list[str]:
    if purpose == "exam":
        return ["舒适分层", "按考点要求准备准考证、证件和文具"]
    return list(wear.base[purpose])


def weather_wear(wear: WearData, weather: WeatherObservation) -> tuple[str, bool]:
    """行动卡和长期经验共用同一套温区、降雨判断。"""
    if weather.status not in ("ok", "degraded") or weather.reason == "FORECAST_OUT_OF_RANGE":
        return ("超出预报范围，请临行复查" if weather.reason == "FORECAST_OUT_OF_RANGE"
                else "暂无天气数据，请临行复查"), False
    temp = weather.apparent_temperature
    label = "体感"
    if temp is None:
        temp, label = weather.air_temperature, "气温"
    if temp is not None:
        clothing = f"{label}约 {temp:g}℃，建议{wear.layers[bisect_right(wear.cuts, temp)]}"
    else:
        clothing = "温度未知，请临行复查"
    rain = weather.precipitation_probability
    rainy = rain >= wear.rain_pct if rain is not None else any(t in (weather.description or "") for t in "雨雪")
    return clothing, rainy


def outfit(purpose: Purpose, wear: WearData, weather: WeatherObservation) -> list[str]:
    items = packing(purpose, wear)
    clothing, rainy = weather_wear(wear, weather)
    items.append(clothing)
    if weather.status in ("ok", "degraded") and weather.reason != "FORECAST_OUT_OF_RANGE" and weather.description:
        items.append(weather.description)
    if rainy:
        items.extend(wear.rain_items)
    return items
