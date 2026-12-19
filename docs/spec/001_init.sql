-- 《赴面 · 南京》SQLite 3.37+ 初始化迁移脚本 (STRICT)
-- 持久化隐私边界：仅存储规则库快照、脱敏待审/已审现场经验、已授权实拍图元数据；
-- 绝不落盘用户原始经验帖、个人资格明细、手机号/微信号与高德原始响应。

PRAGMA foreign_keys = ON;

CREATE TABLE catalog (
    version TEXT PRIMARY KEY,

    payload TEXT NOT NULL
        CHECK(json_valid(payload))
        CHECK(json_extract(payload, '$.version') IS version)
        CHECK(json_type(payload, '$.rules') IS 'array'),

    active INTEGER NOT NULL DEFAULT 0
        CHECK(active IN (0, 1)),

    loaded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
) STRICT;

CREATE UNIQUE INDEX one_active
ON catalog(active)
WHERE active = 1;


CREATE TABLE experience (
    id TEXT PRIMARY KEY,

    owner_session TEXT NOT NULL
        CHECK(length(trim(owner_session)) >= 16),

    venue TEXT NOT NULL
        CHECK(venue IN (
            'yunmicheng',
            'nanjing_south',
            'tianlongsi'
        )),

    observed_on TEXT NOT NULL
        CHECK(date(observed_on) IS observed_on),

    safe_text TEXT NOT NULL
        CHECK(length(trim(safe_text)) BETWEEN 5 AND 500),

    pii_checked INTEGER NOT NULL
        CHECK(pii_checked = 1),

    pii_redacted INTEGER NOT NULL
        CHECK(pii_redacted IN (0, 1)),

    consent INTEGER NOT NULL
        CHECK(consent = 1),

    status TEXT NOT NULL DEFAULT 'pending_review'
        CHECK(status IN (
            'pending_review',
            'verified',
            'rejected'
        )),

    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    reviewed_at TEXT,
    review_basis TEXT,

    CHECK (
        (
            status = 'pending_review'
            AND reviewed_at IS NULL
            AND review_basis IS NULL
        )
        OR
        (
            status <> 'pending_review'
            AND reviewed_at IS NOT NULL
            AND length(trim(coalesce(review_basis, ''))) > 0
        )
    )
) STRICT;


CREATE TRIGGER always_pending
BEFORE INSERT ON experience
WHEN NEW.status <> 'pending_review'
BEGIN
    SELECT RAISE(ABORT, 'pending only');
END;


CREATE INDEX exp_list
ON experience(status, venue, observed_on DESC, id);

CREATE INDEX exp_queue
ON experience(status, created_at);

CREATE INDEX exp_owner
ON experience(owner_session, created_at DESC);


CREATE VIEW published_experience AS
SELECT
    id,
    venue,
    observed_on,
    safe_text,
    reviewed_at
FROM experience
WHERE status = 'verified'
  AND pii_checked = 1
  AND consent = 1;


CREATE TABLE scene (
    id TEXT PRIMARY KEY,

    venue TEXT NOT NULL
        CHECK(venue = 'yunmicheng'),

    spot TEXT NOT NULL,
    asset_path TEXT NOT NULL UNIQUE,
    shot_at TEXT NOT NULL,
    credit TEXT NOT NULL,

    rights_ok INTEGER NOT NULL DEFAULT 0
        CHECK(rights_ok IN (0, 1)),

    privacy_ok INTEGER NOT NULL DEFAULT 0
        CHECK(privacy_ok IN (0, 1)),

    published_at TEXT,

    CHECK (
        published_at IS NULL
        OR (
            rights_ok = 1
            AND privacy_ok = 1
        )
    )
) STRICT;


CREATE INDEX scene_list
ON scene(venue, shot_at DESC)
WHERE published_at IS NOT NULL;
