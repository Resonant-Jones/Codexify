from __future__ import annotations

import pytest

from guardian.queue.redis_queue import _deserialize, _serialize
from guardian.tasks.types import (
    ChatCompletionTask,
    ProjectInstructionSnapshot,
    task_from_dict,
)


def test_instruction_snapshot_round_trips_queue_with_ids_only():
    snapshot = ProjectInstructionSnapshot(project_id=17, revision_id="revision-uuid")
    task = ChatCompletionTask(
        user_id="owner-a",
        project_instruction_snapshot=snapshot,
    )

    payload = _deserialize(_serialize(task))
    assert payload["project_instruction_snapshot"] == {
        "project_id": 17,
        "revision_id": "revision-uuid",
    }
    assert "private instruction text" not in repr(payload)
    restored = task_from_dict(payload)
    assert restored.project_instruction_snapshot == snapshot
    assert restored.to_dict() == task.to_dict()


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"project_id": 17},
        {"project_id": 17, "revision_id": "revision-uuid", "content": "secret"},
    ],
)
def test_instruction_snapshot_rejects_extra_or_missing_fields(payload):
    with pytest.raises(ValueError):
        ProjectInstructionSnapshot.from_dict(payload)
    with pytest.raises(ValueError):
        ChatCompletionTask(
            user_id="owner-a",
            project_instruction_snapshot=payload,
        )
