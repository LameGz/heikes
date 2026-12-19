import sqlite3
from pathlib import Path

import pytest


def insert_experience(connection, **overrides):
    values = {
        "id": "exp-001",
        "owner_session": "anonymous-session-123456",
        "venue": "yunmicheng",
        "observed_on": "2026-12-19",
        "safe_text": "云密城北门入口需要访客登记",
        "pii_checked": 1,
        "pii_redacted": 0,
        "consent": 1,
        "status": "pending_review",
    }
    values.update(overrides)
    connection.execute(
        """
        INSERT INTO experience(
            id, owner_session, venue, observed_on, safe_text,
            pii_checked, pii_redacted, consent, status
        ) VALUES (
            :id, :owner_session, :venue, :observed_on, :safe_text,
            :pii_checked, :pii_redacted, :consent, :status
        )
        """,
        values,
    )


def test_migration_matches_audited_spec_and_creates_owner_index(connection):
    migration = Path(__file__).resolve().parents[2] / "migrations" / "001_init.sql"
    audited = (
        Path(__file__).resolve().parents[3] / "docs" / "spec" / "001_init.sql"
    )
    assert migration.read_text(encoding="utf-8").splitlines() == audited.read_text(
        encoding="utf-8"
    ).splitlines()

    tables = {
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        )
    }
    assert {"catalog", "experience", "scene"} <= tables
    indexes = {row[1] for row in connection.execute("PRAGMA index_list('experience')")}
    assert {"exp_list", "exp_queue", "exp_owner"} <= indexes


def test_pending_submission_is_not_public_until_reviewed(connection):
    insert_experience(connection)
    assert connection.execute("SELECT COUNT(*) FROM published_experience").fetchone()[0] == 0

    connection.execute(
        """
        UPDATE experience
        SET status = 'verified', reviewed_at = '2026-12-19T18:00:00+08:00',
            review_basis = '现场复核入口与登记要求一致'
        WHERE id = 'exp-001'
        """
    )
    row = connection.execute("SELECT * FROM published_experience").fetchone()
    assert row["id"] == "exp-001"
    assert set(row.keys()) == {"id", "venue", "observed_on", "safe_text", "reviewed_at"}


def test_always_pending_trigger_rejects_direct_verified_insert(connection):
    with pytest.raises(sqlite3.IntegrityError, match="pending only"):
        insert_experience(connection, id="exp-verified", status="verified")


@pytest.mark.parametrize(
    "overrides",
    [
        {"owner_session": "short"},
        {"observed_on": "not-a-date"},
        {"safe_text": "1234"},
        {"pii_checked": 0},
        {"consent": 0},
    ],
)
def test_experience_privacy_and_format_checks(connection, overrides):
    with pytest.raises(sqlite3.IntegrityError):
        insert_experience(connection, **overrides)


def test_review_terminal_state_requires_basis(connection):
    insert_experience(connection)
    with pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            "UPDATE experience SET status = 'verified' WHERE id = 'exp-001'"
        )


def test_scene_publication_requires_rights_and_privacy(connection):
    def insert_scene(scene_id, rights_ok, privacy_ok):
        connection.execute(
            """
            INSERT INTO scene(
                id, venue, spot, asset_path, shot_at, credit,
                rights_ok, privacy_ok, published_at
            ) VALUES (?, 'yunmicheng', '园区主标识', ?, '2026-12-19T12:00:00+08:00',
                      '赴面项目组', ?, ?, '2026-12-19T13:00:00+08:00')
            """,
            (scene_id, f"assets/{scene_id}.jpg", rights_ok, privacy_ok),
        )

    insert_scene("scene-ok", 1, 1)
    with pytest.raises(sqlite3.IntegrityError):
        insert_scene("scene-no-rights", 0, 1)
    with pytest.raises(sqlite3.IntegrityError):
        insert_scene("scene-no-privacy", 1, 0)

    assert connection.execute(
        "SELECT COUNT(*) FROM scene WHERE published_at IS NOT NULL"
    ).fetchone()[0] == 1