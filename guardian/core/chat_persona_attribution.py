"""Capture descriptive Persona evidence in the caller's admission transaction."""

from dataclasses import asdict

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from guardian.core.persona_subjects import (
    PERSONA_PROFILE_REF_KIND,
    PersonaSubjectResolutionError,
    ensure_persona_subject,
)
from guardian.db.models import (
    PersonaProfileBinding,
    PersonaProfileRevision,
    PersonaSubjectBinding,
)
from guardian.tasks.types import PersonaSelectionSnapshot


def capture_accepted_persona_attribution(
    session: Session, selection: PersonaSelectionSnapshot | None, account_id: str | None
) -> dict | None:
    if selection is None:
        return None
    if not isinstance(selection, PersonaSelectionSnapshot):
        raise TypeError("Expected server Persona selection snapshot")
    record = {
        "version": 1,
        **asdict(selection),
        "persona_subject_id": None,
        "binding_id": None,
    }
    if account_id is None or selection.profile_revision is None:
        return record

    # The caller holds the canonical User row lock. Keep the exact owned
    # revision and its ownership stable through subject creation and insert.
    revision = session.scalar(
        select(PersonaProfileRevision.revision)
        .join(
            PersonaProfileBinding,
            PersonaProfileBinding.profile_id == PersonaProfileRevision.profile_id,
        )
        .where(
            PersonaProfileRevision.profile_id == selection.profile_id,
            PersonaProfileRevision.revision == selection.profile_revision,
            PersonaProfileBinding.owner_account_id == account_id,
        )
        .with_for_update(read=True)
    )
    if revision is None:
        raise PersonaSubjectResolutionError(
            "Selected owned Persona revision unavailable"
        )
    subject = ensure_persona_subject(
        session, account_id, PERSONA_PROFILE_REF_KIND, selection.profile_id
    )
    # PostgreSQL now() is also the server default for attempt.created_at in
    # this same transaction. The open interval must already cover that instant.
    binding_id = session.scalar(
        select(PersonaSubjectBinding.binding_id)
        .filter_by(
            ref_kind=PERSONA_PROFILE_REF_KIND,
            ref_id=selection.profile_id,
            persona_subject_id=subject.persona_subject_id,
            source_account_id=account_id,
            subject_user_id=account_id,
            valid_until=None,
        )
        .where(PersonaSubjectBinding.valid_from <= func.now())
    )
    if binding_id is None:
        raise PersonaSubjectResolutionError(
            "Selected Persona binding unavailable at capture"
        )
    record.update(persona_subject_id=subject.persona_subject_id, binding_id=binding_id)
    return record
