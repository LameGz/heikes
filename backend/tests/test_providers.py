import asyncio
import logging
from datetime import date
import httpx
import pytest
from app.providers.amap import AmapProvider
from app.providers.weather import WeatherProvider

@pytest.fixture
def mock_client(monkeypatch):
    real_client = httpx.AsyncClient
    def run(handler, coroutine):
        monkeypatch.setattr(httpx, 'AsyncClient', lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw))
        return asyncio.run(coroutine)
    return run

def route_handler(request):
    if 'geocode' in request.url.path:
        return httpx.Response(200, json={'status': '1', 'geocodes': [{'location': '118.1,32.1', 'level': '兴趣点'}]})
    return httpx.Response(200, json={'status': '1', 'route': {'transits': [{'cost': {'duration': '1800'}, 'segments': [{'bus': {'buslines': [{}]}}, {'bus': {'buslines': [{}]}}]}]}})

def test_route_success_and_transfer(mock_client):
    result = mock_client(route_handler, AmapProvider('secret').route('南京南站', '云密城'))
    assert (result.status, result.duration_seconds, result.requires_transfer, result.basis) == ('ok', 1800, None, 'provider_estimate')

def test_timeout_disabled_and_invalid_place(mock_client):
    def timeout(request):
        raise httpx.ReadTimeout('simulated')
    assert mock_client(timeout, AmapProvider('secret').route('南京南站', '云密城')).status == 'unavailable'
    assert mock_client(timeout, WeatherProvider('secret').forecast(date(2026, 12, 21))).air_temperature is None
    assert asyncio.run(AmapProvider('').route('南京南站', '云密城')).status == 'disabled'
    assert asyncio.run(WeatherProvider('').forecast(date.today())).status == 'disabled'
    assert asyncio.run(AmapProvider('secret').route('请联系我微信', '云密城')).reason == 'UNSUPPORTED_PLACE'
    assert asyncio.run(AmapProvider('secret').route('', '云密城')).reason == 'MISSING_PLACE'

def test_ambiguous_and_bad_geocode(mock_client):
    def ambiguous(request):
        return httpx.Response(200, json={'status': '1', 'geocodes': [{'location': '118.1,32.1'}, {'location': '118.2,32.2'}]})
    assert mock_client(ambiguous, AmapProvider('secret').route('南京南站', '云密城')).reason == 'AMBIGUOUS_PLACE'
    def bad(request):
        return httpx.Response(200, json={'status': '1', 'geocodes': [None]})
    assert mock_client(bad, AmapProvider('secret').route('南京南站', '云密城')).status == 'unavailable'

def test_weather_and_forecast_period(mock_client):
    def weather(request):
        return httpx.Response(200, json={'status': '1', 'forecasts': [{'casts': [{'date': '2026-12-21', 'daytemp': '8', 'dayweather': '小雨'}]}]})
    assert mock_client(weather, WeatherProvider('secret').forecast(date(2026, 12, 30))).reason == 'FORECAST_OUT_OF_RANGE'
    result = mock_client(weather, WeatherProvider('secret').forecast(date(2026, 12, 21)))
    assert (result.status, result.air_temperature, result.description) == ('ok', 8, '小雨')
    def bad(request):
        return httpx.Response(200, json={'status': '1', 'forecasts': [{'casts': [{'date': '2026-12-21', 'daytemp': 'nan'}]}]})
    assert mock_client(bad, WeatherProvider('secret').forecast(date(2026, 12, 21))).status == 'unavailable'

def test_debug_logs_do_not_expose_requests(mock_client, caplog):
    caplog.set_level(logging.DEBUG)
    def logged(request):
        logging.getLogger('httpcore.http11').debug('request %s', request.url)
        logging.getLogger('httpx').info('request %s', request.url)
        return route_handler(request)
    mock_client(logged, AmapProvider('secret').route('南京南站', '云密城'))
    assert 'secret' not in caplog.text
    assert 'restapi.amap.com' not in caplog.text
    logging.getLogger('httpcore.http11').debug('ordinary log')
    assert 'ordinary log' in caplog.text


def test_real_httpcore_debug_is_suppressed(monkeypatch, caplog):
    import json
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            body = json.dumps({'status': '1', 'forecasts': [{'casts': [{'date': '2026-12-21', 'daytemp': '8'}]}]}).encode()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)
        def log_message(self, *args):
            pass
    server = HTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    real_client = httpx.AsyncClient
    class LocalTransport(httpx.AsyncBaseTransport):
        def __init__(self):
            self.inner = httpx.AsyncHTTPTransport()
        async def handle_async_request(self, request):
            request.url = request.url.copy_with(scheme='http', host='127.0.0.1', port=server.server_port)
            return await self.inner.handle_async_request(request)
        async def aclose(self):
            await self.inner.aclose()
    monkeypatch.setattr(httpx, 'AsyncClient', lambda **kw: real_client(transport=LocalTransport(), **kw))
    caplog.set_level(logging.DEBUG)
    try:
        result = asyncio.run(WeatherProvider('secret-local-test').forecast(date(2026, 12, 21)))
        assert result.status == 'ok'
        assert 'secret-local-test' not in caplog.text
        assert 'weatherInfo' not in caplog.text
        assert '127.0.0.1' not in caplog.text
    finally:
        server.shutdown()
        thread.join()
        server.server_close()

def test_commute_conflict_and_dynamic_duration(mock_client):
    from app.engine.commute import check_commute
    from app.schemas.claim import ExtractedClaim
    route = mock_client(route_handler, AmapProvider('secret').route('南京南站', '云密城'))
    claim = ExtractedClaim(start=0, end=2, quote='直达', subject='交通', kind='commute_estimate', predicate='direct', polarity='affirm', scope='unspecified', origin='南京南站', destination='云密城')
    from dataclasses import replace
    route = replace(route, requires_transfer=True)
    assert check_commute(claim, route).fact == 'conflict'
    duration = claim.model_copy(update={'predicate': 'duration', 'value': 10.0, 'unit': 'minute'})
    result = check_commute(duration, route)
    assert result.fact == 'needs_check' and result.estimate_minutes == 30
