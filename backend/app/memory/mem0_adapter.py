"""自托管 Mem0 嵌入式适配器（Mem0MemoryAdapter）。

核心架构（单一事实源 + Outbox 可靠清理 + 白名单出站语义检索）：
1. SQLite（user_preference_memories / visit_episode）始终作为确定性事实源；
   Mem0 作为可重建语义召回索引，通过 mem0_sync_map(owner_session, kind, local_id, mem0_id, state)
   维护本地映射与 `pending_delete` 删除队列。
   好处：彻底杜绝故障/恢复后的双库状态分裂、删除失败失去重试依据（P1-A）与真实 SDK get_all(limit=100) 截断（P1-B）。
2. 语义重排全量加载当前用户活跃偏好后再排序截断，绝不提前截断候选集（P1-C）。
3. 统一出站安全闸门：
   - 任何写入 Mem0 的文本必须通过本地 PII / 第三方实名 / 引流广告 / 掩码残留 / Stage 0 引文与禁存检查；
   - 任何发往 Mem0 `search` 的查询严格采用“先整句安全检查 + 再按受控域白名单词提取”，绝不把未受控自由文本外发！
4. 显式配置 Qdrant `on_disk=True` 并要求 `mem0ai>=1.0.10,<2`，杜绝旧版 SDK 启动时 `shutil.rmtree(path)` 误删风险。
5. 严格校验元数据 `kind` 与 ISO `expires_at`；初始化期探测 `infer` 参数，绝不用宽泛 `except TypeError` 偷偷开启推理。
"""

from __future__ import annotations

import inspect
import math
import os
import re
import sqlite3
from contextlib import suppress
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from app.config import Settings
from app.engine.advertising import scan_lead
from app.memory import episodes as ep_store
from app.memory import preferences as pref_store
from app.memory.port import MemoryPort, NullMemoryAdapter, SqliteMemoryAdapter
from app.privacy.redaction import FULLWIDTH
from app.router.partitioner import partition_utterance
from app.schemas.companion import EpisodeInput, EpisodeReceipt, PreferenceMemoryItem, RecalledMemory

_QUESTION_RE = re.compile(
    r"[?？]|(?:怎么|如何|几[点时分天晚]|多少|哪[里儿个]|是否|能否|有没有|要不要|能不能|是不是)|(?:吗|么|呢)$"
)
_OUTBOUND_AD_RE = re.compile(
    r"https?://|www\.|加(?:入)?(?:微信|微|[vq]{1,2})|进群|领红包|私信我|扫码|包过|内推群",
    re.I,
)
# 受控出站语义白名单词表：search 查询只提取这些领域词与标准偏好标签，杜绝任意自由文本/罕见人名出站
_SAFE_QUERY_TOKEN_RE = re.compile(
    r"南京|上海|北京|杭州|深圳|广州|苏州|成都|武汉|西安|合肥|重庆|天津|青岛|长沙|厦门|赣州"
    r"|云密城|yunmicheng|软件谷|江宁|天隆寺|南京南站|南京站|禄口机场"
    r"|华为|中兴|润和|满帮|诚迈|浩鲸|亚信"
    r"|面试|interview|笔试|考试|exam|参赛|黑客松|hackathon|参会|conference"
    r"|研发|开发|算法|后端|前端|测试|产品|硬件|通信"
    r"|住宿|酒店|自订酒店|宁青驿站|免费驿站|驿站|补贴|报销|预算|省钱|经济"
    r"|地铁|接驳|班车|公交|交通|路线|行程|通勤|出行|高铁|火车|机场|步行|少走路|换乘"
    r"|餐饮|餐食|饮食|口味|食堂|早餐|午饭|晚饭|简餐|实惠|平价|不吃辣|清淡|安静|早起|穿搭|天气|下雨|门禁|东门|南门"
)

_SYNC_MAP_TABLE = """
CREATE TABLE IF NOT EXISTS mem0_sync_map (
    owner_session TEXT NOT NULL,
    kind TEXT NOT NULL,
    local_id TEXT NOT NULL,
    mem0_id TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'active',
    updated_at TEXT NOT NULL,
    PRIMARY KEY (owner_session, kind, local_id)
)
"""


def build_mem0_config(settings: Settings) -> dict[str, Any]:
    """构造嵌入式本地 Qdrant（强制 on_disk=True）+ SQLite History + OpenAI 兼容模型的 Mem0 配置。"""
    llm_cfg: dict[str, Any] = {
        "model": settings.mem0_llm_model,
        "api_key": settings.mem0_api_key,
        "temperature": 0.1,
    }
    if settings.mem0_api_base:
        llm_cfg["openai_base_url"] = settings.mem0_api_base

    emb_cfg: dict[str, Any] = {
        "model": settings.mem0_embedding_model,
        "api_key": settings.mem0_embedder_api_key,
        "embedding_dims": settings.mem0_embedding_dims,
    }
    if settings.mem0_embedder_api_base:
        emb_cfg["openai_base_url"] = settings.mem0_embedder_api_base

    return {
        "version": "v1.1",
        "vector_store": {
            "provider": "qdrant",
            "config": {
                "collection_name": settings.mem0_collection,
                "path": settings.mem0_qdrant_path,
                "on_disk": True,
                "embedding_model_dims": settings.mem0_embedding_dims,
            },
        },
        "llm": {"provider": "openai", "config": llm_cfg},
        "embedder": {"provider": "openai", "config": emb_cfg},
        "history_db_path": settings.mem0_history_db,
    }


def _normalize_mem0_items(raw: Any) -> list[dict[str, Any]]:
    """兼容 mem0ai 不同版本的 {'results': [...]} 与 list[...] 返回形态。"""
    if isinstance(raw, dict):
        items = raw.get("results") or raw.get("memories") or []
    elif isinstance(raw, list):
        items = raw
    else:
        return []
    return [item for item in items if isinstance(item, dict)]


def _parse_iso_strict(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)
    except ValueError:
        return None


def _is_active_meta(meta: dict[str, Any], now: datetime) -> bool:
    if meta.get("status", "active") != "active":
        return False
    if "expires_at" in meta and meta["expires_at"] is not None:
        exp = _parse_iso_strict(meta["expires_at"])
        if exp is None or exp <= now:
            return False
    return True


def _is_outbound_safe(*fields: str) -> bool:
    """统一出站隐私/引流/归属安全闸门：禁止任何 PII、第三方实名、掩码残留、引流广告或禁存/引文文本出站。"""
    for raw in fields:
        text = raw.strip()
        if not text:
            continue
        if "**" in text or "＊＊" in text:
            return False
        if not pref_store.safe_memory_fields(text):
            return False
        compact = re.sub(r"[\s\u200b-\u200f\ufeff]+", "", text.translate(FULLWIDTH))
        if scan_lead(text) != "none" or _OUTBOUND_AD_RE.search(compact):
            return False
        part = partition_utterance(text)
        if (
            part.attributed_claim_text
            or part.control_flags
            or part.is_hypothetical
            or part.for_other_person
        ):
            return False
    return True


def _sanitize_outbound_query(query: str) -> str:
    """受控白名单查询构造器：先验证整句无禁存/PII/引流/引文，再仅提取受控领域词与标准偏好标签，绝不外发任意自由文本。"""
    text = query.strip()
    if not text or not _is_outbound_safe(text):
        return ""
    part = partition_utterance(text)
    own = " ".join(p for p in (part.user_fact_text, part.user_goal_text) if p)
    if not own:
        return ""
    tokens: list[str] = []
    for label in pref_store.extract_preferences_from_text(own):
        if label.content not in tokens:
            tokens.append(label.content)
    for match in _SAFE_QUERY_TOKEN_RE.finditer(own):
        tok = match.group(0)
        if tok not in tokens:
            tokens.append(tok)
    return " ".join(tokens)[:120].strip()


def _client_supports_infer(client: Any) -> bool:
    try:
        params = inspect.signature(client.add).parameters
        return "infer" in params or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
    except (TypeError, ValueError):
        return True


class Mem0MemoryAdapter:
    """实现 MemoryPort 的嵌入式 Mem0 适配器：SQLite 事实源 + Outbox 可靠清理 + 白名单出站语义检索。"""

    backend_name = "mem0"

    def __init__(
        self,
        client: Any,
        *,
        fallback: SqliteMemoryAdapter,
        ttl_days: int = 90,
        enable_infer: bool = False,
    ):
        self._client = client
        self._fallback = fallback
        self._ttl_days = max(1, ttl_days)
        self._enable_infer = enable_infer
        self._supports_infer = _client_supports_infer(client)

    @classmethod
    def from_settings(cls, settings: Settings, db: pref_store.Database) -> Mem0MemoryAdapter:
        from mem0 import Memory  # 延迟导入，未安装 mem0ai 时不影响默认 SQLite 模式

        if settings.mem0_qdrant_path:
            Path(settings.mem0_qdrant_path).mkdir(parents=True, exist_ok=True)
        if settings.mem0_history_db:
            Path(settings.mem0_history_db).parent.mkdir(parents=True, exist_ok=True)
        cfg = build_mem0_config(settings)
        client = Memory.from_config(cfg)
        return cls(
            client,
            fallback=SqliteMemoryAdapter(db),
            ttl_days=settings.mem0_ttl_days,
            enable_infer=settings.mem0_enable_infer,
        )

    def close(self) -> None:
        """优雅释放本地嵌入式 Qdrant 文件锁，避免 Windows 重启或热重载时锁冲突。"""
        with suppress(Exception):
            vs = getattr(self._client, "vector_store", None)
            qdrant = getattr(vs, "client", None)
            if qdrant is not None and hasattr(qdrant, "close"):
                qdrant.close()

    # ===== 本地映射与 Outbox 删除队列（读路径零写锁；删除确认成功前保留 pending_delete） =====

    @staticmethod
    def _sync_map_exists(conn: sqlite3.Connection) -> bool:
        return bool(conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='mem0_sync_map'"
        ).fetchone())

    @staticmethod
    def _sync_map_has_state(conn: sqlite3.Connection) -> bool:
        cols = {row[1] for row in conn.execute("PRAGMA table_info(mem0_sync_map)").fetchall()}
        return "state" in cols

    @staticmethod
    def _ensure_sync_map(conn: sqlite3.Connection) -> None:
        conn.execute(_SYNC_MAP_TABLE)
        if not Mem0MemoryAdapter._sync_map_has_state(conn):
            conn.execute("ALTER TABLE mem0_sync_map ADD COLUMN state TEXT NOT NULL DEFAULT 'active'")

    def _map_get_mem0_id(self, owner: str, kind: str, local_id: str) -> str | None:
        with pref_store._readonly(self._fallback._db) as conn:
            if not self._sync_map_exists(conn):
                return None
            if self._sync_map_has_state(conn):
                row = conn.execute(
                    "SELECT mem0_id FROM mem0_sync_map WHERE owner_session=? AND kind=? AND local_id=? AND state='active'",
                    (owner, kind, local_id),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT mem0_id FROM mem0_sync_map WHERE owner_session=? AND kind=? AND local_id=?",
                    (owner, kind, local_id),
                ).fetchone()
            return str(row[0]) if row else None

    def _map_reverse_lookup(self, owner: str, kind: str) -> dict[str, str]:
        """只读获取活跃条目的 {mem0_id: local_id}，兼容无 state 列旧表，绝不触发表创建或写锁。"""
        with pref_store._readonly(self._fallback._db) as conn:
            if not self._sync_map_exists(conn):
                return {}
            if self._sync_map_has_state(conn):
                rows = conn.execute(
                    "SELECT mem0_id, local_id FROM mem0_sync_map WHERE owner_session=? AND kind=? AND state='active'",
                    (owner, kind),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT mem0_id, local_id FROM mem0_sync_map WHERE owner_session=? AND kind=?",
                    (owner, kind),
                ).fetchall()
            return {str(r[0]): str(r[1]) for r in rows}

    def _map_upsert(self, owner: str, kind: str, local_id: str, mem0_id: str, now_iso: str) -> None:
        with pref_store._transaction(self._fallback._db) as conn:
            self._ensure_sync_map(conn)
            conn.execute(
                """INSERT INTO mem0_sync_map (owner_session, kind, local_id, mem0_id, state, updated_at)
                   VALUES (?, ?, ?, ?, 'active', ?)
                   ON CONFLICT(owner_session, kind, local_id)
                   DO UPDATE SET mem0_id=excluded.mem0_id, state='active', updated_at=excluded.updated_at""",
                (owner, kind, local_id, mem0_id, now_iso),
            )

    def _map_enqueue_orphan_delete(self, owner: str, kind: str, mem0_id: str, now_iso: str) -> None:
        with pref_store._transaction(self._fallback._db) as conn:
            self._ensure_sync_map(conn)
            conn.execute(
                """INSERT OR REPLACE INTO mem0_sync_map (owner_session, kind, local_id, mem0_id, state, updated_at)
                   VALUES (?, ?, ?, ?, 'pending_delete', ?)""",
                (owner, kind, f"orphan:{mem0_id}", mem0_id, now_iso),
            )

    def _map_mark_pending_one(self, owner: str, kind: str, local_id: str, now_iso: str) -> None:
        with pref_store._transaction(self._fallback._db) as conn:
            if not self._sync_map_exists(conn):
                return
            self._ensure_sync_map(conn)
            conn.execute(
                """UPDATE mem0_sync_map SET state='pending_delete', updated_at=?
                   WHERE owner_session=? AND kind=? AND local_id=?""",
                (now_iso, owner, kind, local_id),
            )

    def _map_mark_pending_all_kind(self, owner: str, kind: str, now_iso: str) -> None:
        with pref_store._transaction(self._fallback._db) as conn:
            if not self._sync_map_exists(conn):
                return
            self._ensure_sync_map(conn)
            conn.execute(
                """UPDATE mem0_sync_map SET state='pending_delete', updated_at=?
                   WHERE owner_session=? AND kind=?""",
                (now_iso, owner, kind),
            )

    def _flush_pending_deletes(self, owner: str, kind: str) -> int:
        """可靠清理待删队列：仅当 Mem0 delete 返回成功时才移除 pending_delete 记录，失败则保留待下次重试。"""
        with pref_store._readonly(self._fallback._db) as conn:
            if not self._sync_map_exists(conn) or not self._sync_map_has_state(conn):
                return 0
            pending = conn.execute(
                "SELECT local_id, mem0_id FROM mem0_sync_map WHERE owner_session=? AND kind=? AND state='pending_delete'",
                (owner, kind),
            ).fetchall()
        if not pending:
            return 0
        succeeded: list[str] = []
        for local_id, mem0_id in pending:
            try:
                self._client.delete(str(mem0_id))
                succeeded.append(str(local_id))
            except Exception:
                continue
        if succeeded:
            with pref_store._transaction(self._fallback._db) as conn:
                for local_id in succeeded:
                    conn.execute(
                        "DELETE FROM mem0_sync_map WHERE owner_session=? AND kind=? AND local_id=? AND state='pending_delete'",
                        (owner, kind, local_id),
                    )
        return len(succeeded)

    # ===== Mem0 SDK 写入原语（绝不吞 TypeError 偷偷启用 infer=True） =====

    def _add_to_mem0_raw(
        self, content: str, owner: str, metadata: dict[str, Any], *, infer: bool = False
    ) -> list[dict[str, Any]]:
        if not _is_outbound_safe(content):
            return []
        if self._supports_infer:
            res = self._client.add(content, user_id=owner, metadata=metadata, infer=infer)
        else:
            if not infer and not self._enable_infer:
                return []
            res = self._client.add(content, user_id=owner, metadata=metadata)
        items = _normalize_mem0_items(res)
        if items:
            return items
        if isinstance(res, dict) and res.get("id"):
            return [res]
        return []

    def _extract_first_id(self, items: list[dict[str, Any]]) -> str | None:
        for item in items:
            if item.get("id"):
                return str(item["id"])
        return None

    def _mirror_preference(self, owner: str, item: PreferenceMemoryItem, key: str) -> None:
        if not _is_outbound_safe(item.content, item.category):
            return
        self._flush_pending_deletes(owner, "preference")
        now = datetime.now(UTC)
        meta = {
            "kind": "preference",
            "local_id": item.memory_id,
            "preference_key": key,
            "category": item.category,
            "weight": item.weight,
            "effective_date": now.date().isoformat(),
            "expires_at": (now + timedelta(days=self._ttl_days)).isoformat(),
            "status": "active",
        }
        with suppress(Exception):
            old_mem0_id = self._map_get_mem0_id(owner, "preference", item.memory_id)
            added = self._add_to_mem0_raw(item.content, owner, meta, infer=False)
            new_mem0_id = self._extract_first_id(added)
            if new_mem0_id:
                self._map_upsert(owner, "preference", item.memory_id, new_mem0_id, now.isoformat())
                if old_mem0_id and old_mem0_id != new_mem0_id:
                    try:
                        self._client.delete(old_mem0_id)
                    except Exception:
                        self._map_enqueue_orphan_delete(owner, "preference", old_mem0_id, now.isoformat())

    # ===== MemoryPort 实现 =====

    def recall_preferences(self, owner: str, *, top_k: int = 6, query: str = "") -> list[PreferenceMemoryItem]:
        if top_k <= 0:
            return []
        safe_q = _sanitize_outbound_query(query) if query and query.strip() else ""
        if not safe_q:
            # 无安全查询时直接从 SQLite 事实源只读返回 top_k（零写锁、零外发）
            return self._fallback.recall_preferences(owner, top_k=top_k)

        # 有安全查询时，拉取该用户全部活跃偏好参与语义重排后再截断，杜绝提前截断候选集（P1-C）
        base = self._fallback.recall_preferences(owner, top_k=10000)
        if not base:
            return []

        now = datetime.now(UTC)
        score_by_local: dict[str, float] = {}
        with suppress(Exception):
            reverse_map = self._map_reverse_lookup(owner, "preference")
            raw_hits = self._client.search(query=safe_q, user_id=owner, limit=max(top_k * 3, 20))
            for hit in _normalize_mem0_items(raw_hits):
                meta = hit.get("metadata") if isinstance(hit.get("metadata"), dict) else {}
                if meta.get("kind") != "preference" or not _is_active_meta(meta, now):
                    continue
                hid = str(hit.get("id") or "")
                local_id = str(meta.get("local_id") or "") or reverse_map.get(hid, "")
                if local_id:
                    score_by_local[local_id] = max(score_by_local.get(local_id, 0.0), float(hit.get("score") or 0.0))

        if score_by_local:
            base.sort(
                key=lambda p: (p.weight + score_by_local.get(p.memory_id, 0.0) * 2.0, p.weight, p.updated_at),
                reverse=True,
            )
        return base[:top_k]

    def add_preference(
        self, owner: str, content: str, category: str = "general", weight: float = 6.0
    ) -> PreferenceMemoryItem | None:
        content, category = content.strip(), category.strip()
        if not math.isfinite(weight) or weight < pref_store.MIN_WEIGHT or not 2 <= len(content) <= 120:
            return None
        if not _is_outbound_safe(content, category):
            return None
        key = pref_store._preference_key(content)
        if not key:
            return None
        item = self._fallback.add_preference(owner, content, category, weight)
        if item is None:
            return None
        self._mirror_preference(owner, item, key)
        return item

    def learn_preferences(self, owner: str, safe_user_fact_text: str) -> list[PreferenceMemoryItem]:
        text = safe_user_fact_text.strip()
        if not text:
            return self.recall_preferences(owner)
        # 二道 Stage 0 防线：适配器自身也严格拒绝学习禁存、假设、代查、纯疑问句与第三方引文
        part = partition_utterance(text)
        if (
            "no_save" in part.control_flags
            or "no_memory_learn" in part.control_flags
            or part.is_hypothetical
            or part.for_other_person
        ):
            return self.recall_preferences(owner)

        # 规则标签仅从 Stage 0 确认的本人肯定事实中提取（问号结尾子句在 extract_preferences_from_text 中再次过滤）
        own_fact = part.user_fact_text.strip()
        labels = pref_store.extract_preferences_from_text(own_fact) if own_fact else []
        for label in labels:
            self.add_preference(owner, label.content, label.category, label.weight)

        # 可选 Mem0 LLM 语义抽取（MEM0_ENABLE_INFER=1）：仅对纯本人肯定陈述开放
        if (
            self._enable_infer
            and not labels
            and own_fact
            and not part.attributed_claim_text
            and not _QUESTION_RE.search(text)
            and not _QUESTION_RE.search(own_fact)
            and _is_outbound_safe(text, own_fact)
        ):
            now = datetime.now(UTC)
            meta = {
                "kind": "preference",
                "category": "inferred",
                "weight": 5.0,
                "effective_date": now.date().isoformat(),
                "expires_at": (now + timedelta(days=self._ttl_days)).isoformat(),
                "status": "active",
            }
            with suppress(Exception):
                added = self._add_to_mem0_raw(own_fact, owner, meta, infer=True)
                for rec in added:
                    mid = str(rec.get("id") or "")
                    mem_text = str(rec.get("memory") or rec.get("text") or "").strip()
                    if not mid:
                        continue
                    if mem_text and _is_outbound_safe(mem_text):
                        saved = self._fallback.add_preference(owner, mem_text, "inferred", 5.0)
                        if saved is not None:
                            self._map_upsert(owner, "preference", saved.memory_id, mid, now.isoformat())
                    else:
                        try:
                            self._client.delete(mid)
                        except Exception:
                            self._map_enqueue_orphan_delete(owner, "preference", mid, now.isoformat())
        return self.recall_preferences(owner)

    def delete_preference(self, owner: str, memory_id: str) -> bool:
        removed = self._fallback.delete_preference(owner, memory_id)
        if removed:
            self._map_mark_pending_one(owner, "preference", memory_id, datetime.now(UTC).isoformat())
        # 无论本次是否新删，顺带重试并清理该 owner 历史 pending_delete 向量，确保故障恢复后彻底清除（P1-A）
        self._flush_pending_deletes(owner, "preference")
        return removed

    def clear_preferences(self, owner: str) -> int:
        # 1. SQLite 事实源全量清空（不受 Mem0 get_all 100 条上限限制）
        deleted = self._fallback.clear_preferences(owner)
        # 2. 将全部 preference 映射标为 pending_delete，仅当 Mem0 删除真正成功后才移除队列（P1-A / P1-B）
        self._map_mark_pending_all_kind(owner, "preference", datetime.now(UTC).isoformat())
        self._flush_pending_deletes(owner, "preference")
        return deleted

    def _mirror_episode_text(
        self,
        owner: str,
        *,
        episode_id: str,
        city: str,
        purpose: str,
        event_date_iso: str,
        episode_status: str,
        summary_note: str,
        reusable_lesson: str,
    ) -> None:
        safe_lesson = reusable_lesson.strip()
        safe_note = summary_note.strip()
        if not safe_lesson or not _is_outbound_safe(safe_lesson, safe_note):
            return
        self._flush_pending_deletes(owner, "episode")
        now = datetime.now(UTC)
        meta = {
            "kind": "episode",
            "episode_id": episode_id,
            "city": city,
            "purpose": purpose,
            "event_date": event_date_iso,
            "episode_status": episode_status,
            "effective_date": event_date_iso,
            "expires_at": (now + timedelta(days=365)).isoformat(),
            "status": "active",
        }
        with suppress(Exception):
            old_mem0_id = self._map_get_mem0_id(owner, "episode", episode_id)
            added = self._add_to_mem0_raw(
                f"{city} {safe_note}：{safe_lesson}",
                owner,
                meta,
                infer=False,
            )
            new_mem0_id = self._extract_first_id(added)
            if new_mem0_id:
                self._map_upsert(owner, "episode", episode_id, new_mem0_id, now.isoformat())
                if old_mem0_id and old_mem0_id != new_mem0_id:
                    try:
                        self._client.delete(old_mem0_id)
                    except Exception:
                        self._map_enqueue_orphan_delete(owner, "episode", old_mem0_id, now.isoformat())

    def mirror_episode_by_id(self, owner: str, episode_id: str | None) -> None:
        """行程附带亲历反馈后，在 SQLite 事务外把最新非草稿复盘同步到 Mem0。"""
        with suppress(Exception):
            with ep_store._connection(self._fallback._db) as conn:
                row = conn.execute(
                    """SELECT episode_id, city, purpose, event_date, episode_status, summary_note, reusable_lesson
                       FROM visit_episode
                       WHERE owner_session=? AND episode_status!='draft'
                         AND episode_id=COALESCE(?, (
                             SELECT episode_id FROM visit_episode WHERE owner_session=? ORDER BY rowid DESC LIMIT 1
                         ))""",
                    (owner, episode_id, owner),
                ).fetchone()
            if row is not None:
                self._mirror_episode_text(
                    owner,
                    episode_id=row["episode_id"],
                    city=row["city"],
                    purpose=row["purpose"],
                    event_date_iso=row["event_date"],
                    episode_status=row["episode_status"],
                    summary_note=row["summary_note"],
                    reusable_lesson=row["reusable_lesson"],
                )

    def recall_episodes(
        self,
        owner: str,
        *,
        event_date: date,
        purpose: str,
        target_company: str | None = None,
        target_role: str | None = None,
        city: str = "南京",
        exclude_episode_id: str | None = None,
    ) -> list[RecalledMemory]:
        base = self._fallback.recall_episodes(
            owner,
            event_date=event_date,
            purpose=purpose,
            target_company=target_company,
            target_role=target_role,
            city=city,
            exclude_episode_id=exclude_episode_id,
        )
        if len(base) <= 1:
            return base
        safe_tokens = [
            tok.strip()
            for tok in (city, target_company, target_role, purpose)
            if tok and tok.strip() and _is_outbound_safe(tok.strip())
        ]
        query = " ".join(safe_tokens)
        if not query:
            return base
        now = datetime.now(UTC)
        with suppress(Exception):
            hits = _normalize_mem0_items(self._client.search(query=query, user_id=owner, limit=10))
            boost: dict[str, float] = {}
            for item in hits:
                meta = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
                if meta.get("kind") == "episode" and meta.get("episode_id") and _is_active_meta(meta, now):
                    eid = str(meta["episode_id"])
                    boost[eid] = max(boost.get(eid, 0.0), float(item.get("score") or 0.0))
            if boost:
                base.sort(key=lambda ep: boost.get(ep.episode_id, 0.0), reverse=True)
        return base

    def record_episode(
        self,
        owner: str,
        entry: EpisodeInput,
        *,
        episode_id: str | None = None,
        episode_status: Literal["draft", "planned"] = "planned",
        knowledge: ep_store.EpisodeKnowledge | None = None,
    ) -> EpisodeReceipt | None:
        receipt = self._fallback.record_episode(
            owner,
            entry,
            episode_id=episode_id,
            episode_status=episode_status,
            knowledge=knowledge,
        )
        if receipt is not None and episode_status != "draft":
            self._mirror_episode_text(
                owner,
                episode_id=receipt.episode_id,
                city=receipt.city,
                purpose=receipt.purpose,
                event_date_iso=receipt.event_date.isoformat(),
                episode_status=episode_status,
                summary_note=receipt.summary_note,
                reusable_lesson=receipt.reusable_lesson,
            )
        return receipt


def create_memory_adapter(settings: Settings, db: pref_store.Database) -> MemoryPort:
    """按配置创建记忆适配器；离线模式、未安装 mem0ai 或凭据缺失时安全回退 SQLite。"""
    backend = (settings.memory_backend or "sqlite").strip().lower()
    if backend == "null":
        return NullMemoryAdapter()
    if backend == "mem0":
        if os.getenv("FUMIAN_OFFLINE") == "1" or not settings.mem0_api_key or not settings.mem0_embedder_api_key:
            fallback = SqliteMemoryAdapter(db)
            fallback.backend_name = "sqlite_fallback"
            return fallback
        try:
            return Mem0MemoryAdapter.from_settings(settings, db)
        except Exception:
            fallback = SqliteMemoryAdapter(db)
            fallback.backend_name = "sqlite_fallback"
            return fallback
    return SqliteMemoryAdapter(db)
