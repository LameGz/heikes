"""可插拔记忆端口（MemoryPort）。

业务路由与决策引擎只依赖此窄接口，后续可直接替换为 Mem0 / Zep / OpenMemory 等外部记忆组件，
无需改动路由器、核验引擎或行动卡逻辑。
"""

from datetime import date
from typing import Literal, Protocol

from app.memory import episodes as ep_store
from app.memory import preferences as pref_store
from app.schemas.companion import EpisodeInput, EpisodeReceipt, PreferenceMemoryItem, RecalledMemory


class MemoryPort(Protocol):
    """严格区分只读召回与显式写入的记忆端口协议。"""

    def recall_preferences(self, owner: str, *, top_k: int = 6) -> list[PreferenceMemoryItem]:
        """纯只读偏好召回，禁止因普通查询产生不必要写锁。"""
        ...

    def learn_preferences(self, owner: str, safe_user_fact_text: str) -> list[PreferenceMemoryItem]:
        """仅在允许记忆学习且输入已通过 Stage 0 归属切分时调用。"""
        ...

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
        """按场景召回相似历史经历（只读）。"""
        ...

    def record_episode(
        self,
        owner: str,
        entry: EpisodeInput,
        *,
        episode_id: str | None = None,
        episode_status: Literal["draft", "planned"] = "planned",
        knowledge: ep_store.EpisodeKnowledge | None = None,
    ) -> EpisodeReceipt | None:
        """显式写入个人行程记录，仅在路由 ExecutionPolicy 授权时调用。"""
        ...


class SqliteMemoryAdapter:
    """默认本地 SQLite 实现，复用现有脱敏偏好与事件表。"""

    def __init__(self, db: pref_store.Database):
        self._db = db

    def recall_preferences(self, owner: str, *, top_k: int = 6) -> list[PreferenceMemoryItem]:
        return pref_store.recall_top_k(owner, top_k=top_k, db=self._db, learn_from="", persist_decay=False)

    def learn_preferences(self, owner: str, safe_user_fact_text: str) -> list[PreferenceMemoryItem]:
        if not safe_user_fact_text.strip():
            return self.recall_preferences(owner)
        return pref_store.recall_top_k(owner, db=self._db, learn_from=safe_user_fact_text, persist_decay=True)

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
        return ep_store.recall_similar_episodes(
            owner,
            event_date=event_date,
            purpose=purpose,
            target_company=target_company,
            target_role=target_role,
            city=city,
            exclude_episode_id=exclude_episode_id,
            db=self._db,
        )

    def record_episode(
        self,
        owner: str,
        entry: EpisodeInput,
        *,
        episode_id: str | None = None,
        episode_status: Literal["draft", "planned"] = "planned",
        knowledge: ep_store.EpisodeKnowledge | None = None,
    ) -> EpisodeReceipt:
        return ep_store.record_episode(
            owner,
            entry,
            db=self._db,
            episode_id=episode_id,
            episode_status=episode_status,
            knowledge=knowledge,
        )


class NullMemoryAdapter:
    """无记忆降级/单测替身：验证在完全关闭或替换记忆组件时，主链路依旧 100% 成立。"""

    def recall_preferences(self, owner: str, *, top_k: int = 6) -> list[PreferenceMemoryItem]:
        return []

    def learn_preferences(self, owner: str, safe_user_fact_text: str) -> list[PreferenceMemoryItem]:
        return []

    def recall_episodes(self, owner: str, **kwargs) -> list[RecalledMemory]:
        return []

    def record_episode(self, owner: str, entry: EpisodeInput, **kwargs) -> EpisodeReceipt | None:
        return None
