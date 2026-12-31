"""嵌入式 Mem0 记忆适配器单元测试、对抗安全回归、故障恢复一致性、100+ 截断免疫与真实 HTTP 端到端测试。"""

from __future__ import annotations

import builtins
import secrets
import sqlite3
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import connect, initialize_database
from app.main import create_app
from app.memory.mem0_adapter import Mem0MemoryAdapter, build_mem0_config, create_memory_adapter
from app.memory.port import NullMemoryAdapter, SqliteMemoryAdapter
from app.router.partitioner import partition_utterance
from app.schemas.companion import EpisodeInput


class FakeQdrantClient:
    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True


class FakeMem0Client:
    """贴近真实 mem0ai >=1.0.10 的模拟客户端：默认 get_all limit=100、支持 dict/list 返回与故障注入。"""

    def __init__(self, *, return_list: bool = False, default_limit: int = 100) -> None:
        self.items: dict[str, dict[str, Any]] = {}
        self.add_calls: list[dict[str, Any]] = []
        self.search_calls: list[dict[str, Any]] = []
        self.delete_calls: list[str] = []
        self.return_list = return_list
        self.default_limit = default_limit
        self.fail_on_add = False
        self.fail_on_get_all = False
        self.fail_on_search = False
        self.raise_internal_type_error = False
        self.custom_scores: dict[str, float] = {}
        self.vector_store = type("VS", (), {"client": FakeQdrantClient()})()

    def _wrap(self, rows: list[dict[str, Any]]) -> Any:
        return rows if self.return_list else {"results": rows}

    def add(self, content: str, *, user_id: str, metadata: dict[str, Any] | None = None, infer: bool = True) -> Any:
        self.add_calls.append({"content": content, "user_id": user_id, "metadata": dict(metadata or {}), "infer": infer})
        if self.raise_internal_type_error:
            raise TypeError("internal serializer failure")
        if self.fail_on_add:
            raise RuntimeError("mem0 add boom")
        mid = "m0_" + secrets.token_hex(6)
        now_iso = datetime.now(UTC).isoformat()
        rec = {
            "id": mid,
            "memory": content,
            "user_id": user_id,
            "metadata": dict(metadata or {}),
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        self.items[mid] = rec
        return self._wrap([{"id": mid, "memory": content, "event": "ADD"}])

    def get_all(self, *, user_id: str, limit: int | None = None) -> Any:
        if self.fail_on_get_all:
            raise RuntimeError("mem0 get_all boom")
        cap = self.default_limit if limit is None else limit
        rows = [dict(v) for v in self.items.values() if v["user_id"] == user_id]
        return self._wrap(rows[:cap])

    def search(self, *, query: str, user_id: str, limit: int = 10) -> Any:
        self.search_calls.append({"query": query, "user_id": user_id, "limit": limit})
        if self.fail_on_search:
            raise RuntimeError("mem0 search boom")
        rows = []
        for rec in self.items.values():
            if rec["user_id"] != user_id:
                continue
            score = self.custom_scores.get(rec["id"])
            if score is None:
                overlap = sum(1 for ch in set(query) if ch.strip() and ch in rec["memory"])
                score = round(min(0.99, overlap / max(len(set(query)), 1)), 4)
            rows.append({**rec, "score": score})
        rows.sort(key=lambda r: r["score"], reverse=True)
        return self._wrap(rows[:limit])

    def delete(self, memory_id: str) -> None:
        self.delete_calls.append(memory_id)
        self.items.pop(memory_id, None)


class FakeNoInferClient:
    """不接受 infer 参数的精简客户端，验证不会在关闭推理时被隐式调用。"""

    def __init__(self) -> None:
        self.add_calls: list[dict[str, Any]] = []

    def add(self, content: str, *, user_id: str, metadata: dict[str, Any] | None = None) -> Any:
        self.add_calls.append({"content": content, "user_id": user_id, "metadata": dict(metadata or {})})
        return {"results": [{"id": "ni_1", "memory": content}]}

    def get_all(self, *, user_id: str) -> Any:
        return {"results": []}

    def search(self, *, query: str, user_id: str, limit: int = 10) -> Any:
        return {"results": []}

    def delete(self, memory_id: str) -> None:
        pass


def _memory_db() -> sqlite3.Connection:
    conn = connect(":memory:")
    initialize_database(conn)
    return conn


# ===== P0-1: 配置强制 on_disk=True 防误删 + OpenAI 兼容参数 =====

def test_build_mem0_config_forces_on_disk_and_openai_compatible(tmp_path):
    settings = Settings(
        database=tmp_path / "app.db",
        memory_backend="mem0",
        mem0_qdrant_path=str(tmp_path / "qdrant"),
        mem0_history_db=str(tmp_path / "history.db"),
        mem0_collection="custom_col",
        mem0_api_base="https://api.modelverse.cn/v1",
        mem0_api_key="sk-test-llm",
        mem0_llm_model="qwen3.8-flash",
        mem0_embedder_api_base="https://embed.example.invalid/v1",
        mem0_embedder_api_key="sk-test-emb",
        mem0_embedding_model="text-embedding-v3",
        mem0_embedding_dims=1024,
    )
    cfg = build_mem0_config(settings)
    assert cfg["version"] == "v1.1"
    qcfg = cfg["vector_store"]["config"]
    assert cfg["vector_store"]["provider"] == "qdrant"
    assert qcfg["on_disk"] is True  # P0-1: 强制 on_disk=True，彻底杜绝旧版 SDK shutil.rmtree(path)
    assert qcfg["collection_name"] == "custom_col"
    assert qcfg["path"] == str(tmp_path / "qdrant")
    assert qcfg["embedding_model_dims"] == 1024
    assert cfg["llm"]["config"]["openai_base_url"] == "https://api.modelverse.cn/v1"
    assert cfg["embedder"]["config"]["openai_base_url"] == "https://embed.example.invalid/v1"
    assert cfg["history_db_path"] == str(tmp_path / "history.db")
    assert "sk-test-llm" not in repr(settings) and "sk-test-emb" not in repr(settings)


def test_settings_mem0_invalid_ints_fallback_safely(monkeypatch):
    monkeypatch.delenv("FUMIAN_OFFLINE", raising=False)
    monkeypatch.setenv("MEM0_EMBEDDING_DIMS", "not-a-number")
    monkeypatch.setenv("MEM0_TTL_DAYS", "-10")
    s = Settings()
    assert s.mem0_embedding_dims == 1536
    assert s.mem0_ttl_days == 1


def test_create_memory_adapter_modes_and_fallbacks(monkeypatch, tmp_path):
    db = _memory_db()
    try:
        assert create_memory_adapter(Settings(memory_backend="sqlite"), db).backend_name == "sqlite"
        assert isinstance(create_memory_adapter(Settings(memory_backend="null"), db), NullMemoryAdapter)

        monkeypatch.setenv("FUMIAN_OFFLINE", "1")
        ad_off = create_memory_adapter(Settings(memory_backend="mem0", mem0_api_key="sk-1", mem0_embedder_api_key="sk-1"), db)
        assert isinstance(ad_off, SqliteMemoryAdapter) and ad_off.backend_name == "sqlite_fallback"

        monkeypatch.delenv("FUMIAN_OFFLINE", raising=False)
        ad_nokey = create_memory_adapter(Settings(memory_backend="mem0", mem0_api_key="", mem0_embedder_api_key=""), db)
        assert isinstance(ad_nokey, SqliteMemoryAdapter) and ad_nokey.backend_name == "sqlite_fallback"

        real_import = builtins.__import__

        def _block_mem0(name, *args, **kwargs):
            if name == "mem0" or name.startswith("mem0."):
                raise ModuleNotFoundError("No module named 'mem0'")
            return real_import(name, *args, **kwargs)

        monkeypatch.setattr(builtins, "__import__", _block_mem0)
        ad_no_pkg = create_memory_adapter(Settings(memory_backend="mem0", mem0_api_key="sk-1", mem0_embedder_api_key="sk-1"), db)
        assert isinstance(ad_no_pkg, SqliteMemoryAdapter) and ad_no_pkg.backend_name == "sqlite_fallback"

        fake_client = FakeMem0Client()
        monkeypatch.setattr(
            Mem0MemoryAdapter,
            "from_settings",
            classmethod(lambda cls, settings, database: cls(fake_client, fallback=SqliteMemoryAdapter(database))),
        )
        ad_ok = create_memory_adapter(
            Settings(database=tmp_path / "ok.db", memory_backend="mem0", mem0_api_key="sk-1", mem0_embedder_api_key="sk-1"),
            db,
        )
        assert isinstance(ad_ok, Mem0MemoryAdapter) and ad_ok.backend_name == "mem0"
    finally:
        db.close()


# ===== P1-1 & P1-2: 故障恢复零状态分裂 / 永不复活 + 101 条全量清空无截断 =====

def test_p1_fault_recovery_never_splits_state_or_resurrects_cleared():
    db = _memory_db()
    try:
        fake = FakeMem0Client()
        adapter = Mem0MemoryAdapter(fake, fallback=SqliteMemoryAdapter(db))

        # 1. 模拟 Mem0 新增故障，写入「喜欢清淡早餐」
        fake.fail_on_add = True
        added = adapter.add_preference("u1", "喜欢清淡早餐", "food", 6.0)
        assert added is not None

        # 2. Mem0 恢复后查询偏好，必须完整读到（不丢不空）
        fake.fail_on_add = False
        recalled = adapter.recall_preferences("u1")
        assert [p.content for p in recalled] == ["喜欢清淡早餐"]

        # 3. 执行清空，返回 1
        assert adapter.clear_preferences("u1") == 1
        assert adapter.recall_preferences("u1") == []

        # 4. 再次模拟 Mem0 读故障，已清空的偏好绝不复活！
        fake.fail_on_get_all = True
        fake.fail_on_search = True
        assert adapter.recall_preferences("u1") == []
    finally:
        db.close()


def test_p1_clear_preferences_exceeds_mem0_100_limit_completely():
    db = _memory_db()
    try:
        fake = FakeMem0Client(default_limit=100)  # 严格复现真实 SDK 默认 limit=100
        adapter = Mem0MemoryAdapter(fake, fallback=SqliteMemoryAdapter(db))

        for i in range(105):
            item = adapter.add_preference("u1", f"提前出发{i + 1}分钟", "transport", 6.0)
            assert item is not None
        # 同时写入 1 条本人 episode 与 1 条他人 preference，确认不被误删
        ep = adapter.record_episode(
            "u1",
            EpisodeInput(event_date=date(2026, 12, 1), city="南京", purpose="interview", reusable_lesson="东门提前登记。"),
            episode_status="planned",
        )
        other_p = adapter.add_preference("u2", "预算敏感", "budget", 6.0)
        assert ep and other_p
        assert len(fake.items) == 107

        # 全量清空 u1 偏好：必须精确返回 105，且 Mem0 中 u1 偏好剩余 0 条，episode 与 u2 完好保留！
        assert adapter.clear_preferences("u1") == 105
        assert adapter.recall_preferences("u1") == []
        u1_pref_left = [v for v in fake.items.values() if v["user_id"] == "u1" and v["metadata"].get("kind") == "preference"]
        u1_ep_left = [v for v in fake.items.values() if v["user_id"] == "u1" and v["metadata"].get("kind") == "episode"]
        u2_left = [v for v in fake.items.values() if v["user_id"] == "u2"]
        assert len(u1_pref_left) == 0
        assert len(u1_ep_left) == 1
        assert len(u2_left) == 1
    finally:
        db.close()


# ===== P0-3 & P2-1 & P2-2: 统一出站安全闸门 / 严格元数据校验 / 禁止吞 TypeError 偷偷开 infer =====

def test_p0_outbound_privacy_third_party_name_ad_and_search_blocking():
    db = _memory_db()
    try:
        fake = FakeMem0Client()
        adapter = Mem0MemoryAdapter(fake, fallback=SqliteMemoryAdapter(db), enable_infer=True)

        # 1. 手动新增拒绝第三方实名（含“我和王小明一起去南京”）、联系方式、引流与禁存指令
        bad_prefs = [
            "我叫张三",
            "同事王小明喜欢安静",
            "我和王小明一起去南京",
            "朋友李华喜欢地铁",
            "王老师建议早起",
            "小王说靠窗好",
            "微信号：user_12345",
            "手机13800138000",
            "加微信领红包",
            "Jane Doe",
            "别保存，预算敏感",
        ]
        for bad in bad_prefs:
            assert adapter.add_preference("u1", bad) is None
        assert adapter.add_preference("u1", "喜欢安静", weight=3.5) is None
        assert len(fake.add_calls) == 0

        # 2. 自动学习（含 enable_infer=True）拒绝第三方实名、已脱敏掩码、疑问句、第三方引文与独立第三方主语陈述
        for unsafe_text in (
            "同事王小明喜欢安静",
            "我和王小明一起去南京",
            "我叫王小明，手机13800138000，平时爱喝咖啡",
            "联系＊＊，平时喜欢靠窗位置",
            "小红书说面试结束，南门有专车",
            "同事说“地铁优先”",
            "小红书说出门方便，作者自己喜欢地铁",
            "作者自己喜欢地铁",
            "作者本人喜欢地铁",
            "同事喜欢地铁",
            "我喜欢地铁？",
            "明天早上几点有接驳车？",
        ):
            adapter.learn_preferences("u1", unsafe_text)
        assert len(fake.add_calls) == 0

        # 3. 含 PII 但命中标准偏好标签时：仅把脱敏标准标签写入 Mem0，infer=False
        adapter.learn_preferences("u1", "我叫王小明，手机13800138000，预算有限")
        assert len(fake.add_calls) == 1
        assert fake.add_calls[0]["content"] == "预算敏感"
        assert fake.add_calls[0]["infer"] is False

        # 4. 行程保存与重新镜像：含第三方实名（同事王小明建议从南门进）绝不发送到 Mem0
        ep = adapter.record_episode(
            "u1",
            EpisodeInput(
                event_date=date(2026, 12, 10),
                city="南京",
                purpose="interview",
                reusable_lesson="同事王小明建议从南门进",
            ),
            episode_status="planned",
        )
        assert ep is not None
        adapter.mirror_episode_by_id("u1", ep.episode_id)
        assert len(fake.add_calls) == 1  # 未增加任何 Mem0 出站调用！

        # 5. 偏好搜索：包含禁存/PII/第三方实名/引流的 query 严禁外发到 self._client.search
        adapter.recall_preferences("u1", query="别保存，我叫张三，加微信领红包")
        adapter.recall_preferences("u1", query="小红书说加微信领红包")
        adapter.recall_preferences("u1", query="我和王小明一起去南京")
        assert len(fake.search_calls) == 0
        # 即便输入陌生人名+合法城市词，受控白名单查询也绝不把陌生自由文本外发到 search
        adapter.recall_preferences("u1", query="今天去南京云密城面试顺便看天气")
        assert len(fake.search_calls) == 1
        assert set(fake.search_calls[0]["query"].split()) <= {"南京", "云密城", "面试", "天气"}

        # 6. 纯净陈述在 enable_infer=True 时允许走 infer=True，且落本地事实源
        adapter.learn_preferences("u1", "我喜欢住安静靠地铁的房间")
        assert len(fake.add_calls) == 2 and fake.add_calls[1]["infer"] is True
        assert any("安静" in p.content for p in adapter.recall_preferences("u1"))
    finally:
        db.close()


def test_p2_strict_metadata_and_no_typeerror_infer_downgrade():
    db = _memory_db()
    try:
        fake = FakeMem0Client()
        adapter = Mem0MemoryAdapter(fake, fallback=SqliteMemoryAdapter(db), enable_infer=False)

        p1 = adapter.add_preference("u1", "预算敏感", "budget", 6.0)
        p2 = adapter.add_preference("u1", "习惯地铁", "transport", 6.0)
        assert p1 and p2

        # 注入缺失 kind 与非法 expires_at 的恶意/脏元数据，必须被 search 加权与 clear 严格忽略（P2-1）
        fake.items["bad_exp"] = {
            "id": "bad_exp", "user_id": "u1", "memory": "习惯地铁",
            "metadata": {"kind": "preference", "local_id": p2.memory_id, "expires_at": "bad"},
        }
        fake.items["missing_kind"] = {
            "id": "missing_kind", "user_id": "u1", "memory": "无类型条目",
            "metadata": {"expires_at": "bad"},
        }
        fake.custom_scores = {"bad_exp": 0.99, "missing_kind": 0.99}
        recalled = adapter.recall_preferences("u1", query="周三去南京云密城面试")
        assert len(recalled) == 2
        # clear_preferences 不会误删缺失 kind 的外部未知记录
        adapter.clear_preferences("u1")
        assert "missing_kind" in fake.items

        # P2-2: 内部 TypeError 绝不会触发二次无 infer 参数重试
        fake.add_calls.clear()
        fake.raise_internal_type_error = True
        adapter.add_preference("u1", "早餐不吃辣", "food", 6.0)
        assert len(fake.add_calls) == 1 and fake.add_calls[0]["infer"] is False

        # 不支持 infer 参数的精简客户端在 enable_infer=False 时绝不隐式调用 add
        no_infer = FakeNoInferClient()
        adapter_ni = Mem0MemoryAdapter(no_infer, fallback=SqliteMemoryAdapter(db), enable_infer=False)
        assert adapter_ni.add_preference("u1", "偏好安静", "lodging", 6.0) is not None
        assert len(no_infer.add_calls) == 0
    finally:
        db.close()


# ===== P0-4 & P1-4: 引文隔离不误学偏好 + 绝不误杀本人行程事实 =====

def test_p0_p1_partitioner_attribution_isolation_and_user_fact_preservation():
    # P0-4: 无引号多子句引述与短引号引述均归 attributed_claim，user_fact 为空
    for quoted_case in (
        "小红书说宁青驿站免费，预算有限",
        "小红书说：“我喜欢坐地铁，预算有限。”",
        "小红书说：“预算有限”",
        "小红书说面试结束，南门有专车",
        "小红书说宁青驿站免费住30天，预算有限，是真的吗？",
    ):
        part = partition_utterance(quoted_case)
        assert part.user_fact_text == "", f"引文泄漏到 user_fact: {quoted_case} -> {part.user_fact_text}"
        assert part.attributed_claim_text != ""

    # P1-4: 句末标点或显式切换到“我”之后的本人行程事实必须完整保留！
    p1 = partition_utterance("小红书说驿站免费。我去南京，周三下午三点到南京南站，是真的吗？")
    assert "我去南京" in p1.user_fact_text and "周三下午三点到南京南站" in p1.user_fact_text
    assert "小红书说驿站免费" in p1.attributed_claim_text or "驿站免费" in p1.attributed_claim_text

    p2 = partition_utterance("小红书说驿站免费，我明天到南京，住两晚，是真的吗？")
    assert "我明天到南京" in p2.user_fact_text and "住两晚" in p2.user_fact_text

    # 回归：“面试算法岗”绝不可被“试算”子串误判为 hypothetical
    p3 = partition_utterance("今天去南京面试算法岗，住一晚")
    assert p3.is_hypothetical is False and "no_save" not in p3.control_flags
    assert "今天去南京面试算法岗" in p3.user_fact_text

    # P0-A: 引号块绝不能吞掉引号前的禁存控制指令（含“这篇攻略不要再保存”“这条帖子别保存”）
    for ctrl_case in (
        '别保存：“我明天去南京面试”',
        '这篇攻略不要再保存：“我明天去南京面试”，周三去南京云密城面试，住两晚，帮我安排路线',
        '这条帖子别保存：“我明天去南京面试”，周三去南京云密城面试，帮我安排路线',
        "请不要再保存这条经验",
    ):
        pc_ctrl = partition_utterance(ctrl_case)
        assert "no_save" in pc_ctrl.control_flags and "no_memory_learn" in pc_ctrl.control_flags, ctrl_case

    # P0-C: 同事短引号与独立第三方主语陈述（作者自己/作者本人/同事）不得泄漏为本人事实
    for c in (
        "同事说“地铁优先”",
        "同事说“从南门进”",
        "小红书说出门方便，作者自己喜欢地铁",
        "作者自己喜欢地铁",
        "作者本人喜欢地铁",
        "同事喜欢地铁",
    ):
        pc = partition_utterance(c)
        assert pc.user_fact_text == "", f"第三方引文/陈述泄漏: {c} -> {pc.user_fact_text}"


def test_p1_delete_retry_outbox_mixed_100_episodes_and_no_early_rerank_truncation():
    db = _memory_db()
    try:
        fake = FakeMem0Client(default_limit=100)
        adapter = Mem0MemoryAdapter(fake, fallback=SqliteMemoryAdapter(db))

        # P1-A: delete 故障时保留 pending_delete，恢复后再次操作必须彻底清理孤立向量
        m = adapter.add_preference("u1", "喜欢安静", "lodging", 6.0)
        assert m is not None and len(fake.items) == 1
        real_delete = fake.delete

        def _boom(_mid: str) -> None:
            raise RuntimeError("delete down")

        fake.delete = _boom  # type: ignore[method-assign]
        assert adapter.delete_preference("u1", m.memory_id) is True
        assert adapter.recall_preferences("u1") == []
        assert len(fake.items) == 1  # 删除失败，向量暂存

        fake.delete = real_delete  # type: ignore[method-assign]
        assert adapter.delete_preference("u1", m.memory_id) is False
        assert len(fake.items) == 0  # Outbox 重试成功，孤立向量已彻底清理！

        # P1-B: 100 条 episode 占满默认 get_all(limit=100) + 1 条 preference，故障恢复后仍能完整清空 preference
        for i in range(100):
            adapter.record_episode(
                "u_mix",
                EpisodeInput(event_date=date(2026, 1, 1) + timedelta(days=i), city="南京", purpose="interview", reusable_lesson=f"第{i}次东门提前登记。"),
                episode_status="planned",
            )
        pref_mix = adapter.add_preference("u_mix", "早餐清淡", "food", 6.0)
        assert pref_mix is not None and len(fake.items) == 101

        fake.delete = _boom  # type: ignore[method-assign]
        assert adapter.clear_preferences("u_mix") == 1
        assert len(fake.items) == 101  # delete 故障，暂未清掉

        fake.delete = real_delete  # type: ignore[method-assign]
        assert adapter.clear_preferences("u_mix") == 0
        assert len(fake.items) == 100  # 100 条 episode 完好，1 条孤立 preference 被 Outbox 精准清除！
        assert all(v["metadata"].get("kind") == "episode" for v in fake.items.values())

        # P1-C: 25 条活跃偏好重排绝不提前截断（第 0 条权重 5 + 语义分 1.0*2 = 7.0 > 其余权重 6.0）
        items_25 = []
        for i in range(25):
            w = 5.0 if i == 0 else 6.0
            it = adapter.add_preference("u_rank", f"餐食口味第{i}项", "food", w)
            assert it is not None
            items_25.append(it)
        target_mid = next(
            mid for mid, rec in fake.items.items()
            if rec["user_id"] == "u_rank" and rec["metadata"].get("local_id") == items_25[0].memory_id
        )
        fake.custom_scores = {
            mid: (1.0 if mid == target_mid else 0.0)
            for mid, rec in fake.items.items()
            if rec["user_id"] == "u_rank"
        }
        top1 = adapter.recall_preferences("u_rank", top_k=1, query="餐食口味")
        top7 = adapter.recall_preferences("u_rank", top_k=7, query="餐食口味")
        assert top1[0].memory_id == items_25[0].memory_id
        assert top7[0].memory_id == items_25[0].memory_id
    finally:
        db.close()


def test_p1_legacy_sync_map_without_state_column_migrates_cleanly():
    db = _memory_db()
    try:
        # 模拟不含 state 列的旧版 mem0_sync_map 表
        with db:
            db.execute("""
                CREATE TABLE mem0_sync_map (
                    owner_session TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    local_id TEXT NOT NULL,
                    mem0_id TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (owner_session, kind, local_id)
                )
            """)
        fake = FakeMem0Client()
        adapter = Mem0MemoryAdapter(fake, fallback=SqliteMemoryAdapter(db))
        # 只读召回与首次写入均不得抛 OperationalError，且自动完成迁移并写入 Mem0
        assert adapter.recall_preferences("u_old", query="安静") == []
        added = adapter.add_preference("u_old", "喜欢安静", "lodging", 6.0)
        assert added is not None
        assert len(fake.items) == 1
        assert [p.content for p in adapter.recall_preferences("u_old")] == ["喜欢安静"]
        assert adapter.delete_preference("u_old", added.memory_id) is True
        assert len(fake.items) == 0
    finally:
        db.close()


# ===== 同义合并 + 跨会话隔离 + Episode 去重/草稿隔离/语义重排 =====

@pytest.mark.parametrize("return_list", [False, True])
def test_mem0_synonym_merge_owner_isolation_and_episode_recall(return_list):
    db = _memory_db()
    try:
        fake = FakeMem0Client(return_list=return_list)
        adapter = Mem0MemoryAdapter(fake, fallback=SqliteMemoryAdapter(db))

        first = adapter.add_preference("u1", "地铁优先", "transport", 6.0)
        merged = adapter.add_preference("u1", "习惯地铁", "transport", 6.0)
        assert first and merged and first.memory_id == merged.memory_id
        assert merged.content == "地铁优先" and merged.weight == 7.0
        # 旧 Mem0 向量在新向量写入成功后被替换清理，不留重复
        u1_prefs = [v for v in fake.items.values() if v["user_id"] == "u1" and v["metadata"].get("kind") == "preference"]
        assert len(u1_prefs) == 1

        # 跨用户删除隔离
        assert adapter.delete_preference("u2", merged.memory_id) is False
        assert len(adapter.recall_preferences("u1")) == 1

        # 草稿不入 Mem0；planned 入 Mem0 且同 ID 更新不产生重复副本
        draft = adapter.record_episode(
            "u1",
            EpisodeInput(event_date=date(2026, 11, 1), city="南京", purpose="interview", reusable_lesson="草稿不应进入向量库。"),
            episode_status="draft",
        )
        assert draft and sum(1 for v in fake.items.values() if v["metadata"].get("kind") == "episode") == 0

        ep1 = adapter.record_episode(
            "u1",
            EpisodeInput(event_date=date(2026, 11, 5), city="南京", purpose="interview", target_company="华为", reusable_lesson="准备系统设计问答。"),
            episode_status="planned",
        )
        ep2 = adapter.record_episode(
            "u1",
            EpisodeInput(event_date=date(2026, 11, 8), city="南京", purpose="interview", target_company="润和软件", reusable_lesson="提前确认东门访客登记。"),
            episode_status="planned",
        )
        assert ep1 and ep2
        adapter.record_episode(
            "u1",
            EpisodeInput(event_date=date(2026, 11, 8), city="南京", purpose="interview", target_company="润和软件", reusable_lesson="更新后：东门需刷身份证。"),
            episode_id=ep2.episode_id,
            episode_status="planned",
        )
        ep_items = {v["metadata"]["episode_id"]: k for k, v in fake.items.items() if v["metadata"].get("kind") == "episode"}
        assert len(ep_items) == 2

        fake.custom_scores = {ep_items[ep1.episode_id]: 0.2, ep_items[ep2.episode_id]: 0.95}
        recalled = adapter.recall_episodes("u1", event_date=date(2026, 12, 1), purpose="interview", city="南京")
        assert len(recalled) == 2 and recalled[0].episode_id == ep2.episode_id
    finally:
        db.close()


# ===== 真实 HTTP 全路径端到端回归（含 P0-2 / P0-3 / P0-4 / P1-3） =====

def test_mem0_http_end_to_end_full_integration_and_control_guards(tmp_path):
    db_path = tmp_path / "e2e_mem0.db"
    app = create_app(Settings(database=db_path))
    fake = FakeMem0Client()
    with TestClient(app) as client:
        adapter = Mem0MemoryAdapter(fake, fallback=SqliteMemoryAdapter(app.state.db))
        app.state.memory = adapter

        # 1. /health 暴露当前记忆后端为 mem0
        h = client.get("/api/v1/health")
        assert h.status_code == 200 and h.json()["memory_backend"] == "mem0"

        # 2. P0-2 & P0-A: /intent/orchestrate 严格遵守普通与带引号的“别保存”，SQLite 与 Mem0 零写入且零 search
        for orch_msg in (
            "别保存，我明天去南京华为面试研发岗，小红书说加微信领红包，帮我规划行程",
            "别保存：“我明天去南京面试”，帮我规划行程",
        ):
            o_ns = client.post("/api/v1/intent/orchestrate", json={
                "user_message": orch_msg,
                "use_live_llm": False,
                "auto_fetch_community": False,
            })
            assert o_ns.status_code == 200
        with sqlite3.connect(db_path) as check_conn:
            assert check_conn.execute("SELECT COUNT(*) FROM visit_episode").fetchone()[0] == 0
        assert len(fake.add_calls) == 0 and len(fake.search_calls) == 0

        # 3. P0-2 & P0-A & P0-C: /memory/episodes 拒绝禁存/“不要再保存”/第三方引文
        for bad_lesson in ("别保存，小红书说从南门进", "请不要再保存这条经验", "同事说“从南门进”"):
            ep_bad = client.post("/api/v1/memory/episodes", json={
                "event_date": "2026-12-31",
                "reusable_lesson": bad_lesson,
            })
            assert ep_bad.status_code == 422
        assert len(fake.add_calls) == 0

        # 4. P1-3 & P0-A & P0-B: /router/dispatch 中普通、带引号及带“这篇攻略/这条帖子”前缀的禁存均零写入、零 search
        for norec_msg in (
            "周三去南京云密城面试，住两晚，帮我安排路线，别记录",
            "别记录：“我明天去南京面试”，周三去南京云密城面试，住两晚，帮我安排路线",
            "这篇攻略不要再保存：“我明天去南京面试”，周三去南京云密城面试，住两晚，帮我安排路线",
            "这条帖子别保存：“我明天去南京面试”，周三去南京云密城面试，住两晚，帮我安排路线",
        ):
            d_norec = client.post("/api/v1/router/dispatch", json={
                "user_message": norec_msg,
                "save_episode": True,
                "use_live_llm": False,
            })
            assert d_norec.status_code == 200 and d_norec.json()["persisted_episode_id"] is None
        with sqlite3.connect(db_path) as check_conn:
            assert check_conn.execute("SELECT COUNT(*) FROM visit_episode").fetchone()[0] == 0
        assert len(fake.add_calls) == 0 and len(fake.search_calls) == 0

        # 5. P0-B & P0-C: /plan/chat 中引文、独立第三方主语、疑问句与禁存均不写入且禁存零 search 外发
        for msg in (
            "小红书说宁青驿站免费，预算有限",
            "小红书说：“我喜欢坐地铁，预算有限。”",
            "小红书说面试结束，南门有专车",
            "同事说“地铁优先”",
            "小红书说出门方便，作者自己喜欢地铁",
            "作者自己喜欢地铁",
            "作者本人喜欢地铁",
            "同事喜欢地铁",
            "我喜欢地铁？",
            "别保存，我预算有限，怎么去？",
            "别保存，我和王小明一起去南京",
        ):
            r = client.post("/api/v1/plan/chat", json={"message": msg, "plan_context": {}, "use_live_llm": False})
            assert r.status_code == 200 and r.json()["used_memories"] == []
        assert len(fake.add_calls) == 0 and len(fake.search_calls) == 0

        # 6. 正常偏好写入（同时落 SQLite 事实源 + Mem0 语义索引）& timeline-summary 只读展示
        p = client.post("/api/v1/memory/preferences", json={"content": "早餐不吃辣", "category": "food", "weight": 7})
        assert p.status_code == 201
        r_learn = client.post("/api/v1/plan/chat", json={"message": "我预算有限，怎么去？", "plan_context": {}, "use_live_llm": False})
        assert r_learn.status_code == 200 and "预算敏感" in r_learn.json()["used_memories"]
        tl = client.get("/api/v1/memory/timeline-summary")
        assert tl.status_code == 200 and {"早餐不吃辣", "预算敏感"}.issubset(set(tl.json()["top_preferences"]))

        # 7. /router/dispatch：no_save 零落盘但仍可只读召回偏好并产出 DecisionDiff（不改预算/资格）
        d_nosave = client.post("/api/v1/router/dispatch", json={
            "user_message": "周三去南京云密城面试，住两晚，帮我安排路线，别保存",
            "save_episode": True,
            "use_live_llm": False,
        })
        assert d_nosave.status_code == 200
        body_ns = d_nosave.json()
        assert body_ns["persisted_episode_id"] is None
        assert any(diff["area"] == "lodging" and "baseline_budget" in diff["unchanged"] for diff in body_ns["decision_diffs"])
        assert sum(1 for v in fake.items.values() if v["metadata"].get("kind") == "episode") == 0

        # 8. /router/dispatch：正常 save_episode=True 落盘并镜像到 Mem0
        d_save = client.post("/api/v1/router/dispatch", json={
            "user_message": "下周三去南京云密城参加算法面试，住一晚，帮我安排路线",
            "save_episode": True,
            "use_live_llm": False,
        })
        assert d_save.status_code == 200
        ep_id = d_save.json()["persisted_episode_id"]
        assert ep_id is not None
        assert sum(1 for v in fake.items.values() if v["metadata"].get("kind") == "episode") == 1

        # 9. /experiences/rate 亲历反馈后同步更新 Mem0 episode（不持 SQLite 写锁）
        rate_res = client.post("/api/v1/experiences/rate", json={
            "venue": "yunmicheng",
            "target_type": "shuttle",
            "target_id": "t1",
            "vote": "helpful",
            "comment": "早八点东门接驳准点发车很方便",
            "episode_id": ep_id,
            "consent": True,
        })
        assert rate_res.status_code == 201
        ep_texts = [v["memory"] for v in fake.items.values() if v["metadata"].get("kind") == "episode"]
        assert len(ep_texts) == 1 and "早八点东门接驳准点发车很方便" in ep_texts[0]

    # 10. 应用退出时自动调用 Mem0MemoryAdapter.close() 释放 Qdrant 本地文件锁
    assert fake.vector_store.client.closed is True
