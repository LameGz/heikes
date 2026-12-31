"""SQLite 连接与迁移入口；不在此层处理任何用户原帖或 PII。"""

import sqlite3
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MIGRATION_PATH = BACKEND_ROOT / "migrations" / "001_init.sql"
EPISODE_MIGRATION = BACKEND_ROOT / "migrations" / "003_visit_episode.sql"
MVP_V5_MIGRATION = BACKEND_ROOT / "migrations" / "004_mvp_v5_tables.sql"


def connect(database: str | Path = ":memory:") -> sqlite3.Connection:
    target = str(database)
    connection = sqlite3.connect(target)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 5000")
    if target != ":memory:" and "mode=memory" not in target:
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA synchronous = NORMAL")
    return connection


def initialize_episodes(connection: sqlite3.Connection) -> None:
    connection.executescript(EPISODE_MIGRATION.read_text(encoding="utf-8"))
    columns = {row[1] for row in connection.execute("PRAGMA table_info(visit_episode)")}
    if "city" not in columns:
        connection.execute("ALTER TABLE visit_episode ADD COLUMN city TEXT NOT NULL DEFAULT '南京'")
    if "reusable_lesson" not in columns:
        connection.execute("ALTER TABLE visit_episode ADD COLUMN reusable_lesson TEXT NOT NULL DEFAULT ''")
    if "episode_status" not in columns:
        connection.execute("""ALTER TABLE visit_episode ADD COLUMN episode_status TEXT NOT NULL DEFAULT 'planned'
                              CHECK (episode_status IN ('draft', 'planned', 'completed_feedback'))""")
    if "knowledge_json" not in columns:
        connection.execute("ALTER TABLE visit_episode ADD COLUMN knowledge_json TEXT NOT NULL DEFAULT '{}'")


def initialize_database(
    connection: sqlite3.Connection,
    migration_path: str | Path = DEFAULT_MIGRATION_PATH,
) -> None:
    """在真实 SQLite 引擎执行版本化 DDL，而非用模型模拟表结构。"""
    # 001 是审定基线，只在新库执行。增量脚本也覆盖已经上线的旧库。
    if not connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='catalog'").fetchone():
        connection.executescript(Path(migration_path).read_text(encoding="utf-8"))
    ratings = BACKEND_ROOT / "migrations" / "002_experience_rating.sql"
    connection.executescript(ratings.read_text(encoding="utf-8"))
    initialize_episodes(connection)
    if MVP_V5_MIGRATION.exists():
        connection.executescript(MVP_V5_MIGRATION.read_text(encoding="utf-8"))
        obs_cols = {row[1] for row in connection.execute("PRAGMA table_info(field_observation)")}
        if "confirmed_at" not in obs_cols:
            connection.execute("ALTER TABLE field_observation ADD COLUMN confirmed_at TEXT")
        # 迁移旧库时为历史已确认记录回填 confirmed_at，防止 NULL 破坏权威排序
        connection.execute(
            "UPDATE field_observation SET confirmed_at = observed_at WHERE status = 'confirmed' AND confirmed_at IS NULL"
        )
    connection.commit()
