"""v4.1 检索、证据提纯和匿名长期记忆闭环，所有网络请求均走离线传输。"""

import json
from datetime import date
from unittest.mock import AsyncMock

import httpx
import pytest

from app.db import connect, initialize_database
from app.engine import visit_graph
from app.engine.web_clean import blocked_domain, clean_web_snippet
from app.memory.episodes import recall_similar_episodes, record_episode
from app.providers.llm import LLMProvider
from app.providers.tinyfish import TinyFishSearchProvider
from app.schemas.companion import EpisodeInput
from app.schemas.intent import WeatherPoint, WeatherSnapshot

TRIP = "2026年12月21日上午10点去中兴面试算法岗，住一晚，想省钱，查接驳和面经"


def _visit(client, text=TRIP, **opts):
    response = client.post("intent/orchestrate", json={"user_message": text, **opts})
    assert response.status_code == 200
    return response.json()


def _add(client, day, **fields):
    response = client.post("memory/episodes", json={"event_date": day, **fields})
    assert response.status_code == 201
    return response.json()


def _search(request):
    def post(host, title, snippet):
        return {"url": "https://" + host, "title": title, "snippet": snippet}

    rows = [post("post.smzdm.com/a", "中兴算法面试", "南京天隆寺接驳"),
            post("example.org/noise", "周末折扣", "外地旅游分享")]
    if "面试经验" in request.url.params["query"]:
        rows += [post("example.org/other", "面试技巧", "先问候面试官"),
                 post("www.nowcoder.com/zte", "# **中兴算法岗面经**",
                      "MJ-NC-2026-1523 - **作者：** 牛客123号 - \n> 一面25min，两位面试官。\n"
                      "简历项目深挖、手撕算法，另一面试官追问强化学习和控制算法。SSP 属于个案。\n"
                      "--- **电 话**：＊＊＊＊＊＊ 😭"),
                 post("example.org/other-company", "华为算法面经", "三面90分钟。"),
                 post("example.org/negation", "中兴算法面试", "地铁需60分钟，没有手撕。")]
    else:
        rows += [post("example.org/wrong", "算法面试", "在外地参加面经分享会"),
                 post("example.org/local", "南京天隆寺攻略", "## 天隆寺__接驳__，出发前看班次。"),
                 post("example.org/office", "云密城", "**类 型**：写字楼 **物业管理公司**：某公司")]
    return httpx.Response(200, json={"results": rows})


def test_cleaning_preserves_complete_questions():
    for domain in ("smzdm.com", "taobao.com", "jd.com", "pinduoduo.com", "58.com", "anjuke.com",
                   "fang.com", "lianjia.com"):
        assert blocked_domain(domain) and blocked_domain("www." + domain.upper() + ".")
    assert not blocked_domain("notjd.com")
    cleaned = clean_web_snippet("# **类 型**：写字楼\n**电 话**：＊＊＊＊＊＊\n> 简历项目深挖。😭后面...")
    assert cleaned == "简历项目深挖。"
    assert clean_web_snippet("第一句完整。" + "无关短语" * 50) == "第一句完整。"
    text = "时长：25min\n两位面试官\n" + "重复闲聊" * 50 + "\n追问控制算法与强化学习。"
    assert clean_web_snippet(text) == "时长：25min 两位面试官 追问控制算法与强化学习。"


def test_search_and_grounded_prep(v2_client, mock_http):
    v2_client.app.state.tinyfish = TinyFishSearchProvider("https://search.invalid", "mock")
    mock_http(_search)
    result = _visit(v2_client, use_live_llm=False)
    web = result["web_intel"]
    assert web[0]["url"] == "https://www.nowcoder.com/zte"
    assert [r["title"] for r in web if r["category"] == "community_guide"] == ["南京天隆寺攻略"]
    assert "华为" not in str(web)
    assert all(len(r["snippet"]) <= 140 for r in web)
    for token in ("smzdm", "/noise", "/office", "/wrong", "**", "＊", "#", "__", "MJ-NC", "作者", "电 话", "😭"):
        assert token not in str(web)
    brief = result["role_prep_brief"]
    assert brief["source_count"] == len(brief["sources"]) == 1
    assert brief["sources"][0]["url"] == web[0]["url"]
    assert "一位面试官" not in str(brief["interview_format"])
    assert all(s in str(brief["interview_format"]) for s in
               ("25分钟", "两位面试官", "简历项目深挖", "手撕算法", "强化学习", "控制算法"))
    assert all(s in str(brief["prep_methods"]) for s in ("边界用例", "奖励", "稳定性", "个人贡献"))
    assert "SSP" in str(brief["pitfalls"]) and "25分钟" in result["hybrid_summary"]
    assert "确认上车点" in result["hybrid_summary"] and "确认上车点" in str(result["kg_summary"])
    assert "90分钟" not in str(brief) and "60分钟" not in str(brief)
    assert "手撕算法" not in result["combined_post_text"]
    assert _visit(v2_client, "2026年12月22日去开会参会")["role_prep_brief"] is None


@pytest.mark.parametrize("local", [False, True])
def test_recall_before_search_and_writeback(v2_client, mock_http, monkeypatch, local):
    client, state = v2_client, v2_client.app.state
    if local:
        monkeypatch.setattr(visit_graph, "_GRAPH", None)
    may = _add(client, "2026-05-10", purpose="hackathon")
    assert may["city"] == "南京" and "演示" in may["reusable_lesson"]
    june = _add(client, "2026-06-15", target_company="中兴通讯", target_role="算法工程师",
                reusable_lesson="手撕先确认边界，项目要讲清收益。")
    other = _add(client, "2026-09-20", city="上海", target_company="另一公司", target_role="算法")
    _add(client, "2026-12-21", target_company="ZTE", target_role="算法")
    _add(client, "2027-01-03", target_company="中兴", target_role="算法")
    assert client.post("memory/preferences", json={"content": "习惯地铁"}).status_code == 201
    state.weather.snapshot = AsyncMock(return_value=WeatherSnapshot(
        status="ok", source="open_meteo", event=WeatherPoint(apparent_temperature=4, precipitation_probability=90)))
    state.tinyfish = TinyFishSearchProvider("https://search.invalid", "mock")
    state.llm = LLMProvider("https://model.invalid", "mock", "demo")
    prompts = []

    def handle(request):
        if request.method == "GET":
            return _search(request)
        prompt = json.loads(request.content)["messages"][1]["content"]
        prompts.append(prompt)
        data = ({"purpose": "interview", "needs_lodging": True, "hotel_self_booked": False,
                 "asks_food": False, "asks_community": True, "asks_policy": False} if len(prompts) == 1
                else {"choices": [1] * len(json.loads(prompt)["groups"])})
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(data)}}]})

    mock_http(handle)
    result = _visit(client, custom_post_text="仅供本地核验的帖子", use_live_llm=not local)
    memories = result["recalled_memories"]
    assert [m["episode_id"] for m in memories] == [row["episode_id"] for row in (june, other, may)]
    assert memories[0]["match_reason"] == "同公司、同岗位、同活动类型、同城市"
    assert "跨城市同类经验" in memories[1]["match_reason"] and memories[2]["match_reason"] == "同城市"
    assert result["graph_nodes"][:3] == ["intent_router_node", "memory_recall", "weather_node"]
    assert result["graph_nodes"][-3:] == ["kg_context_node", "hybrid_summary_node", "memory_episode_node"]
    assert all(s in result["hybrid_summary"] for s in ("6月", "南京中兴通讯", "复用手撕", "地铁偏好"))
    terms = ["2026-05", "2026-06", "上海", "习惯地铁", june["reusable_lesson"]]
    assert all(s in str(result["kg_summary"]["key_relations"]) for s in terms)
    if local:
        assert not prompts
    else:
        assert len(prompts) == 2
        kg = json.loads(prompts[-1])["kg_context"]
        assert all(s in kg for s in [*terms, "25分钟", "强化学习", "SSP", "奖励"])
        assert not any(s in kg for s in ("仅供本地核验", june["episode_id"], client.cookies["fm_sid"]))
    lesson = client.portal.call(lambda: state.db.execute(
        "SELECT reusable_lesson FROM visit_episode ORDER BY rowid DESC LIMIT 1").fetchone()[0])
    assert 0 < len(lesson) <= 140 and "仅供本地核验" not in lesson and june["reusable_lesson"] not in lesson
    assert all(s in lesson for s in ("中兴算法", "手撕算法", "4℃", "保暖外套", "雨具", "天隆寺", "接驳", "简餐", "住宿", "预算"))
    replay = _visit(client, TRIP.replace("21日", "22日"), use_live_llm=False, auto_fetch_community=False)
    assert replay["recalled_memories"][0]["reusable_lesson"] == lesson
    assert replay["role_prep_brief"]["source_count"] == 0
    client.cookies.clear()
    isolated = _visit(client, use_live_llm=False, auto_fetch_community=False)
    assert not isolated["recalled_memories"] and "习惯地铁" not in str(isolated["kg_summary"])


def test_old_table_upgrade_and_private_lessons():
    db = connect()
    db.executescript("""
        CREATE TABLE visit_episode (episode_id TEXT PRIMARY KEY, owner_session TEXT, month_key TEXT,
            event_date TEXT, purpose TEXT, target_company TEXT, target_role TEXT, arrival_hub TEXT,
            estimated_budget INTEGER, summary_note TEXT, created_at TEXT);
        INSERT INTO visit_episode VALUES ('old','owner','2026-05','2026-05-02','hackathon',
            NULL,NULL,NULL,0,'参赛','2026-05-02');
    """)
    initialize_database(db)
    initialize_database(db)
    old = db.execute("SELECT city, reusable_lesson FROM visit_episode").fetchone()
    assert tuple(old) == ("南京", "")
    receipt = record_episode("owner", EpisodeInput(
        event_date=date(2026, 6, 5), city="杭州", reusable_lesson="我叫张三，电话１３８００１３８０００，邮箱a@example.com"),
        db=db)
    assert not any(s in receipt.reusable_lesson for s in ("张三", "１３８", "example.com"))
    result = recall_similar_episodes("owner", event_date=date(2026, 12, 21), purpose="interview", db=db)
    assert [item.city for item in result] == ["杭州", "南京"]
    assert "演示" in result[-1].reusable_lesson
    db.close()


def test_ranking_duplicates_and_top_three(connection):
    def add(day, **kwargs):
        record_episode("owner", EpisodeInput(event_date=date(2026, 5, day), **kwargs), db=connection)

    add(1, city="上海", target_company="ZTE", purpose="conference")  # 同公司 5
    add(2, city="杭州", target_role="算法岗", purpose="exam")  # 同岗位 4
    add(3, city="杭州", purpose="interview")  # 跨城市同类 4
    add(4, city="南京", purpose="hackathon")  # 同城市 2
    add(5, city="南京", purpose="interview", reusable_lesson="旧计划")  # 同城同类 5
    add(5, city="南京市", purpose="interview", reusable_lesson="新计划")
    recalled = recall_similar_episodes("owner", event_date=date(2026, 12, 21), purpose="interview",
                                      target_company="中兴", target_role="算法", db=connection)
    assert [m.event_date for m in recalled] == ["2026-05-05", "2026-05-01", "2026-05-03"]
    assert recalled[0].reusable_lesson == "新计划"
