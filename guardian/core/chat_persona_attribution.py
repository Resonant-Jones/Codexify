"""Capture descriptive Persona evidence in the caller's admission transaction."""

from contextvars import ContextVar
from dataclasses import asdict, dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from guardian.cognition.system_profiles.resolver import ResolvedSystemProfile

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


@dataclass
class PersonaExecutionObservation:
    """Worker-local evidence, scoped to one invocation and never deserialized."""

    selection: PersonaSelectionSnapshot
    projected: PersonaSelectionSnapshot | None = None
    assembled: PersonaSelectionSnapshot | None = None

    system_message: str = field(default="", repr=False)
    dispatched_attempt_id: str | None = None

    def verify_dispatch(self, messages: list[dict[str, Any]]) -> None:
        if not self.system_message or not any(
            message.get("role") == "system"
            and isinstance(message.get("content"), str)
            and self.system_message in message["content"]
            for message in messages
        ):
            raise ValueError("Dispatch lost the assembled Persona system message")

    def verify(
        self, profile: "ResolvedSystemProfile | None"
    ) -> PersonaSelectionSnapshot:
        if self.selection.profile_revision is not None:
            sources = {"persona_profile_revision"}
        elif self.selection.profile_id is None:
            sources = {"default"}
        else:
            sources = {"catalog", "flow_override", "catalog+flow_override"}
        if profile is None or profile.source not in sources:
            raise ValueError("Unexpected Persona resolution source")
        resolved = PersonaSelectionSnapshot(
            profile.active_profile_id, profile.active_profile_revision
        )
        if resolved != self.selection:
            raise ValueError("Resolved Persona differs from accepted selection")
        return resolved


execution_observation: ContextVar[PersonaExecutionObservation | None] = ContextVar(
    "persona_execution_observation", default=None
)


def corroborate_queue_selection(
    attempt: dict, selection: PersonaSelectionSnapshot | None
) -> PersonaExecutionObservation | None:
    """Only a verified SQL NULL selects historical behavior."""
    record = attempt["accepted_persona_attribution"]
    if record is None:
        return None
    if (
        not isinstance(record, dict)
        or set(record)
        != {
            "version",
            "profile_id",
            "profile_revision",
            "persona_subject_id",
            "binding_id",
        }
        or type(record["version"]) is not int
        or record["version"] != 1
    ):
        raise ValueError("Invalid accepted Persona attribution")
    accepted = PersonaSelectionSnapshot(
        record["profile_id"], record["profile_revision"]
    )
    if not isinstance(selection, PersonaSelectionSnapshot) or selection != accepted:
        raise ValueError("Queue Persona differs from accepted selection")
    subject = record["persona_subject_id"]
    binding = record["binding_id"]
    has_account = attempt["accepted_account_id"] is not None
    if has_account and accepted.profile_revision is not None:
        if not all(
            isinstance(value, str) and value.strip() for value in (subject, binding)
        ):
            raise ValueError("Invalid accepted Persona binding")
    elif subject is not None or binding is not None:
        raise ValueError("Unexpected accepted Persona binding")
    return PersonaExecutionObservation(accepted)
