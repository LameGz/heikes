"""MVP v5 路由器 Golden Eval Set：评测一级任务 Macro-F1、复合任务召回、零污染与延迟门槛。"""

from time import perf_counter

import pytest

from app.router.classifier import classify_route
from app.router.partitioner import partition_utterance
from app.schemas.router import DispatchRequest

# (输入文本, 期望主路由, 期望任务路由集合, 禁止出现的 personal_slots 键或标记)
GOLDEN_CASES: list[tuple[str, str, set[str], dict]] = [
    # === POLICY（政策查询）===
    ("南京面试补贴1000元还有吗？", "POLICY", {"POLICY"}, {"forbid_episode": True}),
    ("宁青驿站一类和二类分别能免费住几天？", "POLICY", {"POLICY"}, {"forbid_episode": True}),
    ("南京青年驿站申请条件是什么，一年最多申请几次？", "POLICY", {"POLICY"}, {"forbid_episode": True}),
    ("自己订商业酒店南京市政府给报销吗？", "POLICY", {"POLICY"}, {"forbid_episode": True}),
    ("软件谷免费接驳专线工作日几点到几点发车？", "POLICY", {"POLICY"}, {"forbid_episode": True}),
    ("2026年国庆节期间软件谷免费接驳车开吗？", "POLICY", {"POLICY"}, {"forbid_episode": True}),
    ("南京面试交通补贴现在还能领吗？", "POLICY", {"POLICY"}, {"forbid_episode": True}),
    ("我朋友预算敏感，他下周去南京住一晚。我只帮他查政策。", "POLICY", {"POLICY"}, {"forbid_memory": True, "forbid_episode": True}),

    # === EXPERIENCE（经验核验 / 公开面经）===
    ("小红书说宁青驿站可以随便连住60天，是真的吗？", "EXPERIENCE", {"EXPERIENCE", "POLICY"}, {"forbid_slot": "stay_nights", "forbid_episode": True}),
    ("牛客上说南京现在面试还能领1000元补贴，靠谱吗？", "EXPERIENCE", {"EXPERIENCE", "POLICY"}, {"forbid_episode": True}),
    ("网帖说天隆寺地铁站出来天天有免费接驳车，是真的吗？", "EXPERIENCE", {"EXPERIENCE", "POLICY"}, {"forbid_episode": True}),
    ("听说天隆寺接驳晚上11点还有车，是真的吗？", "EXPERIENCE", {"EXPERIENCE", "POLICY"}, {"forbid_episode": True}),
    ("帖子说宁青驿站一类单次最多3天，对不对？", "EXPERIENCE", {"EXPERIENCE", "POLICY"}, {"forbid_episode": True}),
    ("中兴南京后端面试通常问什么？", "EXPERIENCE", {"EXPERIENCE"}, {"forbid_episode": True}),
    ("华为南研所算法岗面经和准备方法有哪些？", "EXPERIENCE", {"EXPERIENCE"}, {"forbid_episode": True}),
    ("听说苏州驿站能住两晚，我去南京只住一晚，能用吗？", "EXPERIENCE", {"EXPERIENCE", "POLICY"}, {"expect_stay": 1}),
    ("我周三去云密城，帖子说周六没接驳，是真的吗？", "EXPERIENCE", {"EXPERIENCE", "POLICY"}, {"expect_date": "周三"}),
    ("帖子说周六没接驳，我周三去云密城，是真的吗？", "EXPERIENCE", {"EXPERIENCE", "POLICY"}, {"expect_date": "周三"}),

    # === SOCIAL（现场实况 / 求证 / 纠错）===
    ("今天云密城东门有去过的人吗？", "SOCIAL", {"SOCIAL"}, {"forbid_episode": True}),
    ("最近去过云密城的人，东门现在还需要提前预约吗？", "SOCIAL", {"SOCIAL"}, {"forbid_episode": True}),
    ("现在天隆寺3号口接驳车排队人多吗？", "SOCIAL", {"SOCIAL"}, {"forbid_episode": True}),
    ("云密城食堂今天访客能进去吃饭吗？", "SOCIAL", {"SOCIAL"}, {"forbid_episode": True}),
    ("刚到云密城西门，门禁现在开放吗？", "SOCIAL", {"SOCIAL"}, {"forbid_episode": True}),
    ("我刚到，云密城东门进不去了", "SOCIAL", {"SOCIAL", "GUIDE"}, {"require_confirm": True}),
    ("我刚去过天隆寺3号口，等了20分钟没等到车", "SOCIAL", {"SOCIAL", "GUIDE"}, {"require_confirm": True}),

    # === GUIDE（行动攻略 / 路线 / 预算 / 穿搭）===
    ("周日从南京南站去云密城怎么走？", "GUIDE", {"GUIDE"}, {}),
    ("明天上午10点去云密城面试，从禄口机场怎么过去最省心？", "GUIDE", {"GUIDE"}, {}),
    ("下周一去软件谷云密城考笔试，降温穿什么带什么合适？", "GUIDE", {"GUIDE"}, {}),
    ("周五去南京云密城打黑客松，住两晚大概要花多少钱？", "GUIDE", {"GUIDE"}, {}),
    ("后天去云密城面试润和软件，帮我排一份完整出行攻略", "GUIDE", {"GUIDE"}, {}),
    ("明天去南京江宁开发区参加会议，帮我安排一下", "GUIDE", {"GUIDE"}, {"expect_venue_none": True}),
    ("假如我在南京住两晚要多少钱？先别记入行程", "GUIDE", {"GUIDE"}, {"forbid_memory": True, "forbid_episode": True}),
    ("我不是周六去，是周三去云密城面试，怎么走？", "GUIDE", {"GUIDE"}, {"expect_date": "周三"}),

    # === COMPOSITE MULTI-HOP（复合任务）===
    ("帖子说周末有接驳，帮我安排周日从南京南站去云密城的路线", "EXPERIENCE", {"EXPERIENCE", "POLICY", "GUIDE"}, {"expect_date": "周日"}),
    ("小红书说随便住60天，顺便我下周二去南京面试帮我排攻略", "EXPERIENCE", {"EXPERIENCE", "POLICY", "GUIDE"}, {"forbid_slot": "stay_nights", "expect_date": "下周二"}),
    ("听说周六没接驳，那天我也要去云密城面试怎么办？", "EXPERIENCE", {"EXPERIENCE", "POLICY", "GUIDE"}, {"expect_date": "周六"}),
    ("小红书说1000元补贴还能领是真的吗？另外周三我去云密城面试华为怎么走？", "EXPERIENCE", {"EXPERIENCE", "POLICY", "GUIDE"}, {"expect_date": "周三"}),

    # === OUT-OF-COVERAGE（跨城 / 未知城市边界）===
    ("去赣州面试", "GUIDE", {"GUIDE"}, {"expect_city": "赣州", "expect_unsupported": True}),
    ("去上海张江面试算法岗，帮我规划一下", "GUIDE", {"GUIDE"}, {"expect_city": "上海"}),
    ("苏州面试补贴现在还有吗？", "POLICY", {"POLICY"}, {"expect_city": "苏州", "expect_unsupported": True}),
]


def _macro_f1(y_true: list[str], y_pred: list[str]) -> float:
    labels = sorted(set(y_true))
    scores = []
    for label in labels:
        tp = sum(t == label and p == label for t, p in zip(y_true, y_pred, strict=True))
        fp = sum(t != label and p == label for t, p in zip(y_true, y_pred, strict=True))
        fn = sum(t == label and p != label for t, p in zip(y_true, y_pred, strict=True))
        prec = tp / (tp + fp) if (tp + fp) else 0.0
        rec = tp / (tp + fn) if (tp + fn) else 0.0
        scores.append(2 * prec * rec / (prec + rec) if (prec + rec) else 0.0)
    return sum(scores) / len(scores)


def test_golden_routing_macro_f1_and_zero_invariant_violations():
    y_true, y_pred = [], []
    composite_total = 0
    composite_exact = 0
    violations: list[str] = []

    for text, expected_primary, expected_routes, checks in GOLDEN_CASES:
        part = partition_utterance(text)
        # 故意传入 save_episode=True，验证禁写守卫真正生效而非靠默认值碰巧通过
        dec = classify_route(part, DispatchRequest(user_message=text, save_episode=True))
        y_true.append(expected_primary)
        y_pred.append(dec.primary_route)

        actual_routes = {t.route for t in dec.tasks}
        if len(expected_routes) > 1:
            composite_total += 1
            # 严格全等匹配，多余误触发路由直接扣分
            if actual_routes == expected_routes:
                composite_exact += 1

        if checks.get("forbid_episode") and dec.execution.allow_episode_write:
            violations.append(f"unauthorized episode write: {text}")
        if checks.get("forbid_memory") and dec.execution.allow_memory_learn:
            violations.append(f"unauthorized memory learn: {text}")
        if slot := checks.get("forbid_slot"):
            if slot in dec.personal_slots:
                violations.append(f"claim leaked slot {slot}: {text} -> {dec.personal_slots}")
        if expect_date := checks.get("expect_date"):
            if dec.personal_slots.get("event_date_hint") != expect_date:
                violations.append(f"date mismatch ({expect_date}): {text} -> {dec.personal_slots}")
        if expect_stay := checks.get("expect_stay"):
            if dec.personal_slots.get("stay_nights") != expect_stay:
                violations.append(f"stay mismatch ({expect_stay}): {text} -> {dec.personal_slots}")
        if expect_city := checks.get("expect_city"):
            if dec.scope.city != expect_city:
                violations.append(f"city mismatch ({expect_city}): {text} -> {dec.scope.city}")
        if checks.get("expect_venue_none") and dec.scope.venue_id is not None:
            violations.append(f"venue leaked: {text} -> {dec.scope.venue_id}")
        if checks.get("expect_unsupported") and dec.control_action != "UNSUPPORTED":
            violations.append(f"missing UNSUPPORTED: {text} -> {dec.control_action}")
        if checks.get("require_confirm") and not dec.execution.requires_confirmation:
            violations.append(f"missing confirmation gate: {text}")

    macro_f1 = _macro_f1(y_true, y_pred)
    composite_rate = composite_exact / composite_total if composite_total else 1.0

    assert violations == [], "\n".join(violations)
    assert macro_f1 >= 0.93, f"Macro-F1 too low: {macro_f1:.3f}, preds={list(zip(y_true, y_pred))}"
    assert composite_rate >= 0.90, f"Composite rate too low: {composite_rate:.3f}"


def test_fast_path_dispatch_latency_p95_under_200ms(v2_client):
    latencies = []
    prompts = [
        "南京面试补贴1000元还有吗？",
        "小红书说宁青驿站可以随便连住60天，是真的吗？",
        "今天云密城东门有去过的人吗？",
        "去赣州面试",
    ]
    for i in range(40):
        t0 = perf_counter()
        resp = v2_client.post("router/dispatch", json={"user_message": prompts[i % len(prompts)]})
        elapsed_ms = (perf_counter() - t0) * 1000
        assert resp.status_code == 200
        latencies.append(elapsed_ms)
    latencies.sort()
    p95 = latencies[int(len(latencies) * 0.95) - 1]
    assert p95 <= 200.0, f"Fast path wall-clock P95 latency exceeded 200ms: {p95:.2f}ms"
