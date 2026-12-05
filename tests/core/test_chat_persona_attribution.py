"""Selection-only paths have no ordinary-account subject authority."""

from unittest.mock import Mock

import pytest
import sqlalchemy as sa

from guardian.core.chat_persona_attribution import capture_accepted_persona_attribution
from guardian.db.models import ChatCompletionAttempt
from guardian.tasks.types import PersonaSelectionSnapshot


@pytest.mark.parametrize(
    ("selection", "account"),
    [
        (PersonaSelectionSnapshot(None, None), "owner"),
        (PersonaSelectionSnapshot("compat-profile", None), "owner"),
        (PersonaSelectionSnapshot("selected", 9), None),
    ],
)
def test_selection_without_subject_authority_never_resolves_a_subject(
    selection, account
):
    session = Mock()
    assert capture_accepted_persona_attribution(session, selection, account) == {
        "version": 1,
        "profile_id": selection.profile_id,
        "profile_revision": selection.profile_revision,
        "persona_subject_id": None,
        "binding_id": None,
    }
    assert not session.mock_calls


def test_missing_snapshot_preserves_unknown():
    assert capture_accepted_persona_attribution(Mock(), None, "owner") is None


def test_caller_cannot_supply_subject_evidence():
    with pytest.raises(TypeError, match="server Persona selection"):
        capture_accepted_persona_attribution(
            Mock(), {"persona_subject_id": "forged"}, "owner"
        )


def test_accepted_persona_column_supports_generic_sqlite_schema():
    mapped_column = ChatCompletionAttempt.__table__.c.accepted_persona_attribution
    metadata = sa.MetaData()
    table = sa.Table(
        "attempts",
        metadata,
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(mapped_column.name, mapped_column.type.as_generic()),
    )
    attribution = table.c.accepted_persona_attribution
    record = {
        "version": 1,
        "profile_id": "selected",
        "profile_revision": 9,
        "persona_subject_id": None,
        "binding_id": None,
    }
    engine = sa.create_engine("sqlite://")
    try:
        with engine.begin() as connection:
            metadata.create_all(connection)
            connection.execute(
                table.insert(),
                [
                    {"id": 1, attribution.name: None},
                    {"id": 2, attribution.name: sa.JSON.NULL},
                    {"id": 3, attribution.name: record},
                ],
            )
            assert connection.scalars(
                sa.select(attribution.is_(None)).order_by(table.c.id)
            ).all() == [True, False, False]
            assert connection.scalars(
                sa.select(attribution).order_by(table.c.id)
            ).all() == [None, None, record]
    finally:
        engine.dispose()
