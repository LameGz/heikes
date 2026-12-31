-- MVP v5 持久化底盘：偏好表启动期迁移、决策会话持久化、场点结构化实况脉搏、隐私隔离群聊求证卡与审核撤销日志。
-- 严守隐私边界：原帖正文与敏感资格默认不落盘；求证卡仅含场地与选项，不含个人行程或身份。

CREATE TABLE IF NOT EXISTS user_preference_memories (
    memory_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    preference_key TEXT NOT NULL,
    content TEXT NOT NULL,
    category TEXT NOT NULL,
    weight REAL NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(session_id, preference_key)
);

CREATE INDEX IF NOT EXISTS pref_session_weight
    ON user_preference_memories(session_id, weight DESC, updated_at DESC);

CREATE TABLE IF NOT EXISTS decision_session (
    decision_id TEXT PRIMARY KEY,
    owner_session TEXT NOT NULL CHECK(length(trim(owner_session)) >= 16),
    primary_route TEXT NOT NULL CHECK(primary_route IN ('POLICY', 'EXPERIENCE', 'SOCIAL', 'GUIDE')),
    input_revision INTEGER NOT NULL DEFAULT 1 CHECK(input_revision >= 1),
    result_revision INTEGER NOT NULL DEFAULT 1 CHECK(result_revision >= 1),
    ruleset_version TEXT NOT NULL,
    city TEXT NOT NULL DEFAULT '南京',
    venue_id TEXT,
    saved INTEGER NOT NULL DEFAULT 0 CHECK(saved IN (0, 1)),
    context_json TEXT NOT NULL DEFAULT '{}' CHECK(json_valid(context_json)),
    decision_json TEXT NOT NULL DEFAULT '{}' CHECK(json_valid(decision_json)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
) STRICT;

CREATE INDEX IF NOT EXISTS decision_owner_updated
    ON decision_session(owner_session, updated_at DESC);

CREATE TABLE IF NOT EXISTS field_observation (
    observation_id TEXT PRIMARY KEY,
    owner_session TEXT NOT NULL CHECK(length(trim(owner_session)) >= 16),
    venue_id TEXT NOT NULL CHECK(length(trim(venue_id)) BETWEEN 1 AND 64),
    spot_id TEXT NOT NULL CHECK(length(trim(spot_id)) BETWEEN 1 AND 64),
    obs_type TEXT NOT NULL CHECK(obs_type IN (
        'queue', 'shuttle_wait', 'gate_access', 'visitor_reg', 'canteen', 'lodging_exp'
    )),
    obs_value TEXT NOT NULL CHECK(length(trim(obs_value)) BETWEEN 1 AND 64),
    wait_bucket TEXT,
    visitor_type TEXT NOT NULL DEFAULT 'general' CHECK(visitor_type IN ('general', 'with_invite', 'with_qr', 'other')),
    source_kind TEXT NOT NULL DEFAULT 'direct' CHECK(source_kind IN ('direct', 'share_card', 'editorial', 'official')),
    share_id TEXT,
    window_bucket TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'reported' CHECK(status IN (
        'reported', 'corroborated', 'disputed', 'confirmed', 'stale', 'revoked'
    )),
    observed_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    confirmed_at TEXT,
    revoked_at TEXT,
    revoke_reason TEXT
) STRICT;

CREATE UNIQUE INDEX IF NOT EXISTS field_obs_active_dedupe
    ON field_observation(owner_session, venue_id, spot_id, obs_type, window_bucket)
    WHERE status <> 'revoked';

CREATE INDEX IF NOT EXISTS field_obs_lookup
    ON field_observation(venue_id, spot_id, obs_type, status, expires_at DESC);

CREATE INDEX IF NOT EXISTS field_obs_share
    ON field_observation(share_id)
    WHERE share_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS share_verify_request (
    share_id TEXT PRIMARY KEY,
    owner_session TEXT NOT NULL CHECK(length(trim(owner_session)) >= 16),
    decision_id TEXT,
    question_type TEXT NOT NULL CHECK(question_type IN (
        'gate_access', 'shuttle_wait', 'queue', 'visitor_reg', 'canteen'
    )),
    venue_id TEXT NOT NULL CHECK(length(trim(venue_id)) BETWEEN 1 AND 64),
    spot_id TEXT NOT NULL CHECK(length(trim(spot_id)) BETWEEN 1 AND 64),
    time_window TEXT NOT NULL CHECK(length(trim(time_window)) BETWEEN 1 AND 64),
    question_text TEXT NOT NULL CHECK(length(trim(question_text)) BETWEEN 4 AND 200),
    answer_options_json TEXT NOT NULL CHECK(json_valid(answer_options_json)),
    status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open', 'closed', 'expired')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at TEXT NOT NULL
) STRICT;

CREATE INDEX IF NOT EXISTS share_req_owner
    ON share_verify_request(owner_session, created_at DESC);

CREATE TABLE IF NOT EXISTS moderation_log (
    log_id TEXT PRIMARY KEY,
    target_kind TEXT NOT NULL CHECK(target_kind IN ('field_observation', 'experience', 'experience_rating')),
    target_id TEXT NOT NULL,
    action TEXT NOT NULL CHECK(action IN ('approve', 'reject', 'revoke', 'confirm')),
    actor TEXT NOT NULL CHECK(length(trim(actor)) >= 2),
    reason TEXT NOT NULL CHECK(length(trim(reason)) >= 2),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
) STRICT;

CREATE INDEX IF NOT EXISTS mod_log_target
    ON moderation_log(target_kind, target_id, created_at DESC);
