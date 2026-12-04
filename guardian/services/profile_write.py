"""Shared first-write behavior for an already authorized account profile."""

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from guardian.db.models import UserProfile


def get_or_insert_profile(
    session: Session, owner_id: str, *, initial_greeting_name: str | None = None
) -> tuple[UserProfile, bool]:
    """Keep the caller's transaction intact when another writer creates first."""
    query = select(UserProfile).where(UserProfile.user_id == owner_id)
    profile = session.scalar(query)
    if profile is not None:
        return profile, False

    try:
        with session.begin_nested():
            profile = UserProfile(user_id=owner_id, greeting_name=initial_greeting_name)
            session.add(profile)
            session.flush()
    except IntegrityError:
        # The unique account binding arbitrates inserts without holding a
        # parent-row lock against callers that insert into the same FK.
        profile = session.scalar(query)
        if profile is None:
            raise
        return profile, False
    return profile, True
