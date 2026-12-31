"""可插拔记忆端口（MemoryPort）。

业务路由、偏好接口与决策引擎只依赖此窄接口，可零侵入切换 SqliteMemoryAdapter / Mem0MemoryAdapter / NullMemoryAdapter。
"""

from datetime import date
from typing import Literal, Protocol

from app.memory import episodes as ep_store
from app.memory import preferences as pref_store
from app.schemas.companion import EpisodeInput, EpisodeReceipt, PreferenceMemoryItem, RecalledMemory


class MemoryPort(Protocol):
    """严格区分只读召回与显式写入的记忆端口协议。"""

    backend_name: str

    def recall_preferences(self, owner: str, *, top_k: int = 6, query: str = "") -> list[PreferenceMemoryItem]:
        """纯只读偏好召回，禁止因普通查询产生不必要写锁。"""
        ...

    def add_preference(
        self, owner: str, content: str, category: str = "general", weight: float = 6.0
    ) -> PreferenceMemoryItem | None:
        """显式添加单条偏好（必须先过 PII 与引流拦截）。"""
        ...

    def learn_preferences(self, owner: str, safe_user_fact_text: str) -> list[PreferenceMemoryItem]:
        """仅在允许记忆学习且输入已通过 Stage 0 归属切分时调用。"""
        ...

    def delete_preference(self, owner: str, memory_id: str) -> bool:
        """删除本人单条偏好（必须校验 owner 归属）。"""
        ...

    def clear_preferences(self, owner: str) -> int:
        """清空本人偏好（绝不影响他人或行程事件）。"""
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

    backend_name = "sqlite"

    def __init__(self, db: pref_store.Database):
        self._db = db

    def recall_preferences(self, owner: str, *, top_k: int = 6, query: str = "") -> list[PreferenceMemoryItem]:
        return pref_store.recall_top_k(owner, top_k=top_k, db=self._db, learn_from="", persist_decay=False)

    def add_preference(
        self, owner: str, content: str, category: str = "general", weight: float = 6.0
    ) -> PreferenceMemoryItem | None:
        return pref_store.add_memory(owner, content, category, weight, db=self._db)

    def learn_preferences(self, owner: str, safe_user_fact_text: str) -> list[PreferenceMemoryItem]:
        if not safe_user_fact_text.strip():
            return self.recall_preferences(owner)
        return pref_store.recall_top_k(owner, db=self._db, learn_from=safe_user_fact_text, persist_decay=True)

    def delete_preference(self, owner: str, memory_id: str) -> bool:
        return pref_store.delete_memory(owner, memory_id, db=self._db)

    def clear_preferences(self, owner: str) -> int:
        return pref_store.clear_memories(owner, db=self._db)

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
    ) -> EpisodeReceipt | None:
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

    backend_name = "null"

    def recall_preferences(self, owner: str, *, top_k: int = 6, query: str = "") -> list[PreferenceMemoryItem]:
        return []

    def add_preference(
        self, owner: str, content: str, category: str = "general", weight: float = 6.0
    ) -> PreferenceMemoryItem | None:
        return None

    def learn_preferences(self, owner: str, safe_user_fact_text: str) -> list[PreferenceMemoryItem]:
        return []

    def delete_preference(self, owner: str, memory_id: str) -> bool:
        return False

    def clear_preferences(self, owner: str) -> int:
        return 0

    def recall_episodes(self, owner: str, **kwargs) -> list[RecalledMemory]:
        return []

    def record_episode(self, owner: str, entry: EpisodeInput, **kwargs) -> EpisodeReceipt | None:
        return None
