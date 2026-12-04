"""Selection-only paths have no ordinary-account subject authority."""

from unittest.mock import Mock

import pytest

from guardian.core.chat_persona_attribution import capture_accepted_persona_attribution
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
