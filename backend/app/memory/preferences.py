"""只保存主动添加的偏好或规则命中的固定标签。问答原文和行程均不入库。"""

import math
import re
import secrets
import sqlite3
from contextlib import closing, contextmanager, nullcontext
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app import config
from app.db import connect
from app.privacy.redaction import FULLWIDTH, mask_pii
from app.schemas.companion import PreferenceMemoryAddRequest, PreferenceMemoryItem

DECAY_FACTOR = 0.97
THRESHOLD = 2.0
MIN_WEIGHT = 4.0
MAX_WEIGHT = 10.0
TOP_K = 6
Database = sqlite3.Connection | str | Path | None

_TABLE = """
CREATE TABLE IF NOT EXISTS user_preference_memories (
    memory_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    preference_key TEXT NOT NULL,
    content TEXT NOT NULL,
    category TEXT NOT NULL,
    weight REAL NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(session_id, preference_key)
)
"""

# 捕获规则不包含任何会写入数据库的用户原文。
_RULES = (
    ("lodging", "自订酒店", r"自(?:己|行)?(?:预)?[订定](?:了)?(?:酒店|宾馆)|酒店自[订定]"),
    ("budget", "预算敏感", r"预算(?:比较|很|有点)?(?:敏感|有限|紧张|紧|低)|(?:想|尽量|希望|需要)省钱|能省[就则]省"),
    ("lodging", "优先免费驿站", r"(?:优先|首选|想住|倾向)(?:申请|住|使用)?(?:免费的?)?(?:宁青)?驿站|(?:免费|宁青)驿站优先"),
    ("transport", "习惯地铁", r"(?:习惯|优先|偏好|喜欢|首选|倾向)(?:乘坐|坐|搭乘|搭|乘)?地铁|地铁(?:优先|出行优先)"),
    ("transport", "接驳优先", r"(?:优先|偏好|喜欢|首选|习惯)(?:坐|乘坐)?(?:免费)?接驳(?:车)?|(?:免费)?接驳(?:车)?优先"),
    ("purpose", "研发岗面试", r"(?:研发|开发|算法)(?:工程师|岗位|岗)?(?:的)?面试|面试(?:的是)?(?:研发|开发|算法)(?:工程师|岗位|岗)?"),
    ("purpose", "笔试/考试", r"笔试/考试|笔试|考试"),
    ("food", "偏好实惠餐饮", r"(?:偏好|喜欢|想吃|优先|吃)吃?(?:经济)?(?:实惠|便宜|平价)的?(?:餐饮|简餐|饭菜|饭)?"
                       r"|(?:吃饭|餐饮)(?:想|要|偏好|喜欢)?(?:实惠|便宜|平价)"),
)
_NEGATIVE = re.compile(r"(?:不|没|别|避免|拒绝|无需|无意|不用|不想|不是|不要|不再|没有|不需要|取消|不打算)(?:去|参加|考虑|安排|坐)?$")
_IDENTITY = re.compile(
    r"(?:我叫|我姓|叫我|姓名|名字|名叫|联系人|实名|本人是|我是(?!来|去|要|想|参加|面试|研发|考|预算))"
    r"\s*[:：]?\s*(?:[a-zA-Z]+(?: [a-zA-Z]+)*|[\u4e00-\u9fff·]{1,24})"
)
_CONTACT = re.compile(r"电话|手机|微信|加微|(?:^|\W)(?:vx|wx|wechat|weixin|qq)(?:号|id|\W)|wxid_", re.I)
_SURNAMES = (
    r"(?:欧阳|司马|上官|诸葛|东方|皇甫|"
    r"[赵钱孙李吴郑王冯陈褚卫蒋沈韩杨朱秦许何吕张刘徐黄林胡郭马罗梁宋谢唐邓曹彭曾肖田董袁潘杜戴程蔡范汪陆丁任姚叶余钟高苏龚]|"
    r"周(?![一二三四五六日末]))"
)
_NON_PERSON_AFTER_SURNAME = (
    r"高铁|高校|高峰|高速|高德|高新|高频|高价|高性|高档|"
    r"苏州|徐州|沈阳|郑州|黄山|黄河|马路|马上|林荫|金山|金融|金陵|"
    r"白领|白天|白色|田野|方案|方便|方向|方法|方式|程序|程度|进程|行程|钟楼|钟山|"
    r"周[一二三四五六日末边围期]|孙中山"
)
_SIGNATURE = re.compile(
    rf"(?:^|[,、。:;])(?!{_NON_PERSON_AFTER_SURNAME}){_SURNAMES}[\u4e00-\u9fff]{{1,2}}"
    rf"(?:$|[,、。:;]|喜欢|偏好|习惯|想住|优先|建议|推荐|说|提到|告诉|提醒|一起|去|到|住|吃)"
)
_ROLE_NAME = re.compile(
    rf"(?:同事|朋友|同学|室友|学长|学姐|学弟|学妹|师兄|师姐|老师|导师|面试官|HR|经理|主管|老板|联系人|介绍人|作者|博主|楼主|网友)\s*(?!{_NON_PERSON_AFTER_SURNAME}){_SURNAMES}[\u4e00-\u9fff]{{1,2}}"
    rf"|(?:^|[,、。:;])(?:小|老){_SURNAMES}(?=[说提建告发带给去住喜偏习想优,、。:;]|$)"
    rf"|{_SURNAMES}(?:先生|女士|小姐|经理|主管|老师|导师|同学|同事|师兄|师姐|学长|学姐|总|工)(?=[说提建告发带给去住喜偏习想优的,、。:;]|$)"
    rf"|(?:和|跟|与|同|陪|约|替)\s*(?!{_NON_PERSON_AFTER_SURNAME}){_SURNAMES}[\u4e00-\u9fff]{{1,2}}(?=[一起去到住吃聊玩说看面考参来走,、。:;]|$)"
    rf"|(?!{_NON_PERSON_AFTER_SURNAME}){_SURNAMES}(?:小|大|阿)[\u4e00-\u9fff]"
)


def redact_text(text: str) -> str:
    """在已有联系方式掩码上再去掉自报姓名。"""
    return _IDENTITY.sub("＊＊", mask_pii(text))


def extract_preferences_from_text(text: str) -> list[PreferenceMemoryAddRequest]:
    clean = re.sub(r"\s+", "", redact_text(text).translate(FULLWIDTH))
    # 逐子句判断：以问号结尾的疑问子句（如“我喜欢地铁？”）不得被误学为确定偏好
    clauses = re.findall(r"[^,。!?;；\n]+[?？]?", clean)
    results = []
    seen_labels: set[str] = set()
    for clause in clauses:
        if clause.endswith(("?", "？")):
            continue
        for category, label, pattern in _RULES:
            if label in seen_labels:
                continue
            for match in re.finditer(pattern, clause):
                if _NEGATIVE.search(clause[:match.start()]):
                    continue
                if re.match(r"^(?:吗|么|是否|是什么)", clause[match.end():]):
                    continue
                results.append(PreferenceMemoryAddRequest(content=label, category=category))
                seen_labels.add(label)
                break
    return results


def _preference_key(content: str) -> str:
    compact = re.sub(r"[\s。.!！]+", "", content.translate(FULLWIDTH)).casefold()
    for _, label, pattern in _RULES:
        if re.fullmatch(pattern, compact):
            return label
    return compact


def safe_memory_fields(*fields: str) -> bool:
    for value in fields:
        view = re.sub(r"[\s\u200b-\u200f\ufeff]+", "", value.translate(FULLWIDTH))
        if not view or redact_text(view) != view or _CONTACT.search(view) or "\0" in view:
            return False
        # 拒绝没有语境的姓名、夹在偏好前后的署名以及“同事王小明/王老师”等第三方实名。
        if _SIGNATURE.search(view) or _ROLE_NAME.search(view) or re.fullmatch(r"[A-Z][a-z]+(?: [A-Z][a-z]+)+", value):
            return False
        if re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]{5,19}", view) and re.search(r"\d", view):
            return False
    return True


def get_settings():
    # 已有应用通过 app.state.settings / Settings.database 注入配置。
    return getattr(config, "get_settings", config.Settings)()


def database_path(settings) -> str | Path:
    return settings.db_path if hasattr(settings, "db_path") else settings.database


@contextmanager
def _readonly(db: Database):
    if isinstance(db, sqlite3.Connection):
        yield db
    else:
        with closing(connect(db if db is not None else database_path(get_settings()))) as conn:
            yield conn


def _table_exists(conn: sqlite3.Connection) -> bool:
    return bool(conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='user_preference_memories'"
    ).fetchone())


def _effective_weight(weight: float, stamp: str, now: datetime) -> tuple[float, int, datetime]:
    updated = datetime.fromisoformat(stamp)
    if updated.tzinfo is None:
        updated = updated.replace(tzinfo=UTC)
    days = max(0, (now - updated).days)
    effective = weight * (DECAY_FACTOR ** days) if days >= 1 else weight
    return effective, days, updated


@contextmanager
def _transaction(db: Database):
    # 主应用沿用其连接（包括 :memory:），独立调用只关闭自己创建的连接。
    if isinstance(db, sqlite3.Connection):
        manager = nullcontext(db)
    else:
        manager = closing(connect(db if db is not None else database_path(get_settings())))
    with manager as conn, conn:
        if not _table_exists(conn):
            conn.execute(_TABLE)
        conn.execute("BEGIN IMMEDIATE")
        yield conn


def _decay(conn: sqlite3.Connection, session_id: str, now: datetime) -> None:
    rows = conn.execute(
        "SELECT memory_id, weight, updated_at FROM user_preference_memories WHERE session_id=?",
        (session_id,),
    ).fetchall()
    for memory_id, weight, stamp in rows:
        updated = datetime.fromisoformat(stamp)
        if updated.tzinfo is None:
            updated = updated.replace(tzinfo=UTC)
        days = (now - updated).days
        if days < 1:
            continue
        weight *= DECAY_FACTOR ** days
        if weight < THRESHOLD:
            conn.execute("DELETE FROM user_preference_memories WHERE session_id=? AND memory_id=?",
                         (session_id, memory_id))
        else:
            # 只推进整天，不让高频读取抹去不足一天的余量。
            conn.execute("UPDATE user_preference_memories SET weight=?, updated_at=? "
                         "WHERE session_id=? AND memory_id=?",
                         (weight, (updated + timedelta(days=days)).isoformat(), session_id, memory_id))


def _upsert(conn: sqlite3.Connection, session_id: str, key: str, content: str, category: str,
            weight: float, now: datetime) -> PreferenceMemoryItem:
    row = conn.execute(
        """INSERT INTO user_preference_memories
           (memory_id, session_id, preference_key, content, category, weight, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(session_id, preference_key) DO UPDATE SET
               weight=min(?, max(weight, excluded.weight) + 1), updated_at=excluded.updated_at
           RETURNING memory_id, content, category, weight, updated_at""",
        (secrets.token_hex(16), session_id, key, content, category, min(weight, MAX_WEIGHT),
         now.isoformat(), MAX_WEIGHT),
    ).fetchone()
    return PreferenceMemoryItem(**dict(row))


def add_memory(session_id: str, content: str, category: str = "general", weight: float = 6.0,
               *, db: Database = None) -> PreferenceMemoryItem | None:
    content, category = content.strip(), category.strip()
    if not math.isfinite(weight) or weight < MIN_WEIGHT or not 2 <= len(content) <= 120:
        return None
    if not safe_memory_fields(content, category):
        return None
    key = _preference_key(content)
    if not key:
        return None
    with _transaction(db) as conn:
        now = datetime.now(UTC)
        _decay(conn, session_id, now)
        return _upsert(conn, session_id, key, content, category, weight, now)


def recall_top_k(session_id: str, top_k: int = TOP_K, *, db: Database = None,
                 learn_from: str = "", persist_decay: bool = True) -> list[PreferenceMemoryItem]:
    """只读路径不触发建表与写锁；仅在有学习写入或明确需要落盘衰减时开启写事务。"""
    labels = extract_preferences_from_text(learn_from) if learn_from else []
    now = datetime.now(UTC)

    if not labels:
        with _readonly(db) as conn:
            if not _table_exists(conn):
                return []
            raw_rows = conn.execute(
                """SELECT memory_id, content, category, weight, updated_at
                   FROM user_preference_memories WHERE session_id=?""",
                (session_id,),
            ).fetchall()
            if not raw_rows:
                return []
            needs_write = False
            computed: list[tuple[float, str, PreferenceMemoryItem]] = []
            for row in raw_rows:
                eff, days, updated = _effective_weight(row["weight"], row["updated_at"], now)
                if days >= 1:
                    needs_write = True
                if eff >= THRESHOLD:
                    stamp = (updated + timedelta(days=days)).isoformat() if days >= 1 else row["updated_at"]
                    computed.append((
                        eff,
                        stamp,
                        PreferenceMemoryItem(
                            memory_id=row["memory_id"],
                            content=row["content"],
                            category=row["category"],
                            weight=eff,
                            updated_at=stamp,
                        ),
                    ))
            if not persist_decay or not needs_write:
                computed.sort(key=lambda item: (item[0], item[1]), reverse=True)
                return [item[2] for item in computed[:max(0, top_k)]]

    with _transaction(db) as conn:
        _decay(conn, session_id, now)
        for label in labels:
            _upsert(conn, session_id, label.content, label.content, label.category, label.weight, now)
        rows = conn.execute(
            """SELECT memory_id, content, category, weight, updated_at FROM user_preference_memories
               WHERE session_id=? ORDER BY weight DESC, updated_at DESC, rowid DESC LIMIT ?""",
            (session_id, max(0, top_k)),
        )
        return [PreferenceMemoryItem(**dict(row)) for row in rows]


def delete_memory(session_id: str, memory_id: str, *, db: Database = None) -> bool:
    with _transaction(db) as conn:
        return bool(conn.execute("DELETE FROM user_preference_memories WHERE session_id=? AND memory_id=?",
                                 (session_id, memory_id)).rowcount)


def clear_memories(session_id: str, *, db: Database = None) -> int:
    with _transaction(db) as conn:
        return conn.execute("DELETE FROM user_preference_memories WHERE session_id=?", (session_id,)).rowcount
