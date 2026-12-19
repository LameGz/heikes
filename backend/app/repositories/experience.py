"""只接受已在业务层移除敏感字段的经验内容。"""

import secrets
import sqlite3
from datetime import date

from app.schemas.base import Venue
from app.schemas.experience import ExperienceListResponse, ExperienceReceipt, PublicExperience, RatingReceipt


def rate(connection: sqlite3.Connection, *, owner_session: str, venue: Venue, target_type: str,
         target_id: str, vote: str, safe_comment: str | None, pii_redacted: bool) -> RatingReceipt:
    rating_id = secrets.token_hex(16)
    with connection:
        connection.execute(
            """INSERT INTO experience_rating
               (id, owner_session, venue, target_type, target_id, vote, safe_comment,
                pii_checked, pii_redacted, consent)
               VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, 1)""",
            (rating_id, owner_session, venue, target_type, target_id, vote, safe_comment, int(pii_redacted)),
        )
    return RatingReceipt(rating_id=rating_id)


def submit(connection: sqlite3.Connection, *, owner_session: str, venue: Venue, observed_on: date,
           safe_text: str, pii_redacted: bool) -> ExperienceReceipt:
    submission_id = secrets.token_hex(16)
    with connection:
        connection.execute(
            """INSERT INTO experience
               (id, owner_session, venue, observed_on, safe_text, pii_checked,
                pii_redacted, consent, status)
               VALUES (?, ?, ?, ?, ?, 1, ?, 1, 'pending_review')""",
            (submission_id, owner_session, venue, observed_on.isoformat(), safe_text, int(pii_redacted)),
        )
    return ExperienceReceipt(submission_id=submission_id, status="pending_review", publicly_visible=False)


def list_experiences(connection: sqlite3.Connection, owner_session: str,
                     venue: Venue | None, limit: int, offset: int) -> ExperienceListResponse:
    public = connection.execute(
        """SELECT id, venue, observed_on, safe_text, reviewed_at FROM published_experience
           WHERE (? IS NULL OR venue = ?)
           ORDER BY observed_on DESC, id LIMIT ? OFFSET ?""",
        (venue, venue, limit, offset),
    )
    receipts = connection.execute(
        """SELECT id, status FROM experience WHERE owner_session = ?
           ORDER BY created_at DESC, rowid DESC LIMIT 100""",
        (owner_session,),
    )
    return ExperienceListResponse(
        items=[PublicExperience(**row) for row in public],
        my_submissions=[
            ExperienceReceipt(submission_id=row["id"], status=row["status"],
                              publicly_visible=row["status"] == "verified")
            for row in receipts
        ],
    )
