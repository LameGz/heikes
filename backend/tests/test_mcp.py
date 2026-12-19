import asyncio
import copy
import importlib.util
import sys
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SCRIPT = Path(__file__).resolve().parents[2] / 'mcp' / 'server.py'
spec = importlib.util.spec_from_file_location('fumian_mcp_server', SCRIPT)
server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(server)

CONTEXT = {'purpose': 'interview', 'arrival_at': '2026-12-21T07:00:00+08:00',
           'event_at': '2026-12-21T10:00:00+08:00', 'needs_lodging': True}
DATA = {'context': CONTEXT, 'advice': '面试可以领取1000元补贴'}


def test_E18_contract_and_injections():
    output = server.verify_visit_advice(DATA).model_dump(mode='json')
    assert output['findings'] and output['findings'][0]['evidence']
    server.ToolOutput.model_validate(output)
    bad = copy.deepcopy(DATA)
    bad['route'] = {}
    with pytest.raises(ValueError):
        server.ToolInput.model_validate(bad)
    for change in ('extra', 'url', 'id', 'title', 'action_url', 'coordinates', 'route'):
        bad = copy.deepcopy(output)
        f = bad['findings'][0]
        if change == 'extra': f['coordinates'] = [118, 32]
        if change == 'url': f['evidence'][0]['url'] = 'https://evil.example/'
        if change == 'id': f['evidence'][0]['id'] = 'G'
        if change == 'title': f['evidence'][0]['title'] = '伪造标题'
        if change == 'action_url': f['action'] = '访问 https://evil.example/'
        if change == 'coordinates': f['action'] = '坐标 118.12345,32.12345'
        if change == 'route': f['action'] = '路线明细：经过某站'
        with pytest.raises(ValueError):
            server.ToolOutput.model_validate(bad)


def test_stdio_client():
    async def run():
        params = StdioServerParameters(command=sys.executable, args=["-B", str(SCRIPT)])
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as client:
                await client.initialize()
                tools = await client.list_tools()
                tool = next(t for t in tools.tools if t.name == 'verify_visit_advice')
                assert tool.annotations.read_only_hint and not tool.annotations.open_world_hint
                result = await client.call_tool('verify_visit_advice', DATA)
                assert not result.is_error, result.content
                assert result.structured_content['findings'][0]['fact'] == 'expired'
                invalid = await client.call_tool('verify_visit_advice', {**DATA, 'secret': '13812345678'})
                assert invalid.is_error
                assert '13812345678' not in str(invalid)
    asyncio.run(run())
