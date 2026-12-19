"""高德 Web 服务地理编码与路径规划 2.0。只发送已知地点，不转发原帖。"""

import re

import httpx

from .observations import RouteObservation
from .transport import private_request

PLACES = {
    "南京南站": "南京南站", "南京南": "南京南站", "南京站": "南京站",
    "天隆寺": "天隆寺地铁站", "天隆寺站": "天隆寺地铁站", "天隆寺地铁站": "天隆寺地铁站",
    "新街口": "新街口地铁站", "云密城": "云密城", "云密路北": "云密路北公交站",
    "南京禄口国际机场": "南京禄口国际机场", "南京禄口机场": "南京禄口国际机场",
    "禄口机场": "南京禄口国际机场", "禄口国际机场": "南京禄口国际机场",
}
_LOCATION = re.compile(r"^\d{2,3}\.\d+,\d{1,2}\.\d+$")


class AmapProvider:
    def __init__(self, api_key: str):
        self.api_key = api_key.strip()

    async def route(self, origin: str, destination: str) -> RouteObservation:
        if not self.api_key:
            return RouteObservation(status='disabled')
        if not origin or not destination:
            return RouteObservation(status='unavailable', reason='MISSING_PLACE')
        if origin not in PLACES or destination not in PLACES:
            return RouteObservation(status='unavailable', reason='UNSUPPORTED_PLACE')
        with private_request():
            try:
                return await self._fetch(origin, destination)
            except (httpx.HTTPError, ValueError, TypeError, KeyError, AttributeError, OverflowError):
                return RouteObservation(status="unavailable", reason="ROUTE_UNAVAILABLE")

    async def _fetch(self, origin: str, destination: str) -> RouteObservation:
        async with httpx.AsyncClient(timeout=5) as client:
            coords = []
            for place in (origin, destination):
                response = await client.get(
                    "https://restapi.amap.com/v3/geocode/geo",
                    params={"key": self.api_key, "address": PLACES[place], "city": "南京"},
                )
                response.raise_for_status()
                data = response.json()
                if not isinstance(data, dict) or data.get('status') != '1' or not isinstance(data.get('geocodes'), list):
                    return RouteObservation(status='unavailable', reason='PLACE_NOT_FOUND')
                matches = data['geocodes']
                if len(matches) > 1:
                    return RouteObservation(status='unavailable', reason='AMBIGUOUS_PLACE')
                if len(matches) != 1 or not isinstance(matches[0], dict):
                    return RouteObservation(status='unavailable', reason='PLACE_NOT_FOUND')
                match = matches[0]
                location = match.get('location')
                if not isinstance(location, str) or not _LOCATION.fullmatch(location) or match.get('level') in ('省', '市', '区县'):
                    return RouteObservation(status='unavailable', reason='PLACE_NOT_FOUND')
                coords.append(location)
            response = await client.get(
                "https://restapi.amap.com/v5/direction/transit/integrated",
                params={"key": self.api_key, "origin": coords[0], "destination": coords[1],
                        "city1": "025", "city2": "025", "show_fields": "cost"},
            )
            response.raise_for_status()
            data = response.json()
            routes = data.get('route', {}).get('transits', []) if data.get('status') == '1' else []
            if not isinstance(routes, list) or not routes:
                raise ValueError()
            route = routes[0]
            duration = int(route.get('cost', {}).get('duration', route.get('duration', '')))
            if duration <= 0:
                raise ValueError()
            segments = route.get('segments')
            transfer = None
            if isinstance(segments, list) and segments:
                lines = 0
                for segment in segments:
                    bus = segment.get('bus', {})
                    buslines = bus.get('buslines', [])
                    if not isinstance(buslines, list):
                        raise ValueError()
                    lines += bool(buslines)
                # 一条推荐方案换乘不代表所有路线都必须换乘。
                if lines == 1:
                    transfer = False
            return RouteObservation(status='ok', duration_seconds=duration, requires_transfer=transfer)
