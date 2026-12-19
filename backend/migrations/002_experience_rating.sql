-- 评判与原有公开经验隔离，只写脱敏后的可选评论，不保存原帖、行程或凭据。
CREATE TABLE IF NOT EXISTS experience_rating (
    id TEXT PRIMARY KEY,
    owner_session TEXT NOT NULL CHECK(length(owner_session) >= 16),
    venue TEXT NOT NULL CHECK(venue IN ('yunmicheng', 'nanjing_south', 'tianlongsi')),
    target_type TEXT NOT NULL CHECK(target_type IN ('post', 'shuttle', 'food', 'lodging')),
    target_id TEXT NOT NULL CHECK(length(trim(target_id)) BETWEEN 1 AND 160),
    vote TEXT NOT NULL CHECK(vote IN ('helpful', 'outdated_or_pitfall')),
    safe_comment TEXT CHECK(safe_comment IS NULL OR length(trim(safe_comment)) BETWEEN 1 AND 500),
    pii_checked INTEGER NOT NULL CHECK(pii_checked = 1),
    pii_redacted INTEGER NOT NULL CHECK(pii_redacted IN (0, 1)),
    consent INTEGER NOT NULL CHECK(consent = 1),
    status TEXT NOT NULL DEFAULT 'pending_review' CHECK(status IN ('pending_review', 'verified', 'rejected')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    reviewed_at TEXT,
    review_basis TEXT,
    CHECK ((status = 'pending_review' AND reviewed_at IS NULL AND review_basis IS NULL)
        OR (status <> 'pending_review' AND reviewed_at IS NOT NULL AND length(trim(coalesce(review_basis,''))) > 0))
) STRICT;

CREATE TRIGGER IF NOT EXISTS rating_pending
BEFORE INSERT ON experience_rating WHEN NEW.status <> 'pending_review'
BEGIN
    SELECT RAISE(ABORT, 'pending only');
END;

CREATE INDEX IF NOT EXISTS rating_queue ON experience_rating(status, created_at);
