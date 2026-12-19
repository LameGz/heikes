CREATE TABLE IF NOT EXISTS visit_episode (
    episode_id TEXT PRIMARY KEY,
    owner_session TEXT NOT NULL,
    month_key TEXT NOT NULL CHECK (month_key = substr(event_date, 1, 7)),
    event_date TEXT NOT NULL,
    city TEXT NOT NULL DEFAULT '南京',
    reusable_lesson TEXT NOT NULL DEFAULT '',
    episode_status TEXT NOT NULL DEFAULT 'planned'
        CHECK (episode_status IN ('draft', 'planned', 'completed_feedback')),
    knowledge_json TEXT NOT NULL DEFAULT '{}',
    purpose TEXT NOT NULL CHECK (purpose IN ('interview', 'exam', 'conference', 'hackathon')),
    target_company TEXT,
    target_role TEXT,
    arrival_hub TEXT,
    estimated_budget INTEGER NOT NULL CHECK (estimated_budget >= 0),
    summary_note TEXT NOT NULL,
    created_at TEXT NOT NULL
) STRICT;

CREATE INDEX IF NOT EXISTS visit_episode_owner_month
    ON visit_episode(owner_session, month_key DESC, event_date DESC);
