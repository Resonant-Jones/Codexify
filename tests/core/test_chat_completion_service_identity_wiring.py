from __future__ import annotations

from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from guardian.cognition import system_prompt_builder
from guardian.cognition.guardian_role_prompt import GUARDIAN_ROLE_PROMPT
from guardian.cognition.identity_resolution import ResolvedImprint, ResolvedPersona
from guardian.cognition.imprints import store as imprint_store
from guardian.cognition.personas import store as persona_store
from guardian.cognition.system_profiles import store as profile_store
from guardian.cognition.system_profiles.resolver import resolve_thread_system_profile
from guardian.core import chat_completion_service
from guardian.core.chat_completion_service import build_sanitized_payload_summary
from guardian.db.models import Base, Imprint, Persona
from guardian.tasks.chat_deadline import AcceptedChatTaskDeadlineExceeded
from guardian.tasks.types import ChatCompletionTask, PersonaSelectionSnapshot
from guardian.tests.test_persona_profile_runtime import _persona_profile_session


def _setup_session_factory():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        future=True,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(
        bind=engine,
        tables=[Imprint.__table__, Persona.__table__],
    )
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def _fake_retrieval_plan():
    return SimpleNamespace(
        intent=SimpleNamespace(value="identity"),
        effective_depth=SimpleNamespace(value="normal"),
        default_scope=SimpleNamespace(value="thread"),
        time_mode=SimpleNamespace(value="current"),
        graph_allowance=SimpleNamespace(value="allowed"),
        retrieval_needed=False,
        allow_global_fallback=False,
        escalation_order=[],
        reasons=[],
    )


@pytest.fixture
def _runtime_prompt_setup(monkeypatch: pytest.MonkeyPatch):
    Session = _setup_session_factory()
    imprint_store._set_session_factory(Session)
    persona_store._set_session_factory(Session)

    monkeypatch.setattr(
        system_prompt_builder,
        "get_docs_for",
        lambda *_args, **_kwargs: [],
    )
    monkeypatch.setattr(
        system_prompt_builder,
        "estimate_token_cost_for_docs",
        lambda _docs: 0,
    )
    monkeypatch.setattr(chat_completion_service, "resolve_thread_system_profile", None)
    monkeypatch.setattr(
        chat_completion_service,
        "validate_llm_config",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        chat_completion_service,
        "resolve_retrieval_plan",
        lambda *args, **kwargs: _fake_retrieval_plan(),
    )
    monkeypatch.setattr(
        chat_completion_service,
        "get_settings",
        lambda: SimpleNamespace(
            LLM_PROVIDER="groq",
            LOCAL_LLM_MODEL="runtime-local-model",
            DEFAULT_LOCAL_MODEL="runtime-local-model",
            LLM_MODEL="runtime-local-model",
        ),
    )
    monkeypatch.setattr(
        chat_completion_service.dependencies,
        "CHAT_PROVIDER",
        "groq",
        raising=False,
    )
    monkeypatch.setattr(
        chat_completion_service.dependencies,
        "DEFAULT_MODEL",
        "runtime-default-model",
        raising=False,
    )
    monkeypatch.setattr(
        chat_completion_service.dependencies,
        "_vector_store",
        None,
        raising=False,
    )
    monkeypatch.setattr(
        chat_completion_service.dependencies,
        "_memory_store",
        None,
        raising=False,
    )
    monkeypatch.setattr(
        chat_completion_service.dependencies,
        "_sensors",
        None,
        raising=False,
    )

    class _FakeBroker:
        def __init__(self, *args, **kwargs) -> None:
            pass

        async def assemble(
            self,
            thread_id,
            query,
            depth_mode,
            user_id,
            project_id=None,
            source_mode="project",
            retrieval_policy=None,
            **kwargs,
        ):
            _ = retrieval_policy, kwargs
            return {"semantic": [], "graph": []}, {
                "documents": [],
                "graph": [],
                "source_mode": source_mode,
            }

    monkeypatch.setattr(chat_completion_service, "ContextBroker", _FakeBroker)

    mock_chatlog_db = SimpleNamespace(
        get_chat_thread=lambda thread_id: {
            "id": thread_id,
            "user_id": "u1",
            "project_id": 7,
            "thread_config": None,
            "active_profile_id": None,
        },
        list_messages=lambda thread_id, limit, offset: [
            {"id": 1, "role": "user", "content": "What changed?"}
        ],
    )
    monkeypatch.setattr(
        chat_completion_service.dependencies,
        "chatlog_db",
        mock_chatlog_db,
        raising=False,
    )
    return Session


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "authored",
    [
        pytest.param("  Keep answers brief.  ", id="single-line"),
        pytest.param("First instruction.\nSecond instruction.", id="multiline"),
        pytest.param("First paragraph.\n\n\nNext paragraph.", id="blank-lines"),
        pytest.param("Outline:\n    nested\n\tdeeply nested", id="indentation"),
        pytest.param(
            "- First\n  - Nested\n\n```py\nif ready:\n    run()\n```", id="markdown"
        ),
        pytest.param("Говори ясно.\r\n保留换行。\n🌱", id="unicode-crlf"),
        pytest.param("Hard break.  \nTabbed break.\t\nEnd.", id="trailing-whitespace"),
    ],
)
async def test_completion_embeds_exact_persisted_character_prompt(
    _runtime_prompt_setup, monkeypatch, authored
):
    monkeypatch.setattr(
        chat_completion_service,
        "resolve_thread_system_profile",
        resolve_thread_system_profile,
    )
    monkeypatch.setattr(
        chat_completion_service.dependencies.chatlog_db,
        "get_chat_thread",
        lambda thread_id: {"id": thread_id, "user_id": "account-a"},
    )
    with _persona_profile_session():
        profile_store.create_persona_profile(
            account_id="account-a",
            profile_id="character",
            name="Character",
            system_prompt=authored,
            model_provider="local",
            model_id="local-model",
            temperature=0.2,
        )
        saved = profile_store.get_persona_profile_revision_manifest(
            "character", account_id="account-a", revision=1
        )
        assert saved is not None
        task = ChatCompletionTask(
            user_id="account-a",
            thread_id=1,
            persona_selection_snapshot=PersonaSelectionSnapshot("character", 1),
        )
        messages, _, _, bundle, _ = (
            await chat_completion_service.build_messages_for_llm(task)
        )

    system = messages[0]
    assert system["role"] == "system"
    assert GUARDIAN_ROLE_PROMPT.strip() in system["content"]
    assert "system_prompt:\n  " + saved.prompt.system_prompt in system["content"]
    assert bundle["_prompt_meta"]["profile_truncated"] is False


@pytest.mark.asyncio
async def test_build_messages_for_llm_uses_persisted_active_imprint_and_persona(
    _runtime_prompt_setup,
):
    imprint = imprint_store.save_imprint(
        "u1",
        7,
        status="draft",
        guardian_name="Auri",
        preferred_name="Friend",
        style="playful-dry",
        metrics={"persona_draft": "Speak like a calm guide."},
    )
    imprint_store.activate_imprint(imprint.id)
    persona = persona_store.set_persona(
        "u1",
        7,
        body="Speak like a calm guide.",
        source="imprint_zero_seed",
    )

    task = ChatCompletionTask(
        user_id="local", thread_id=1, max_context=50, depth_mode="normal"
    )

    (
        messages_for_llm,
        provider,
        model,
        bundle,
        trace,
    ) = await chat_completion_service.build_messages_for_llm(task)

    assert messages_for_llm[0]["role"] == "system"
    system_content = messages_for_llm[0]["content"]
    assert GUARDIAN_ROLE_PROMPT.strip() in system_content
    assert "=== IMPRINT_ZERO ===" in system_content
    assert "=== PERSONA ===" in system_content
    assert "Auri" in system_content
    assert "Speak like a calm guide." in system_content

    prompt_meta = bundle["_prompt_meta"]
    assert prompt_meta["resolved_imprint_source"] == "active_scope"
    assert prompt_meta["resolved_persona_source"] == "active_scope"
    assert prompt_meta["resolved_persona_id"] == persona.id
    assert prompt_meta["persona_has_body"] is True

    summary = build_sanitized_payload_summary(
        messages_for_llm,
        bundle,
        provider=provider,
        model=model,
    )
    assert summary["has_system_prompt"] is True
    assert summary["persona_or_imprint_present"] is True
    assert summary["message_count"] >= 2
    assert trace is not None


@pytest.mark.asyncio
async def test_build_messages_for_llm_prefers_thread_persona_override_without_rebinding_actor(
    _runtime_prompt_setup,
    monkeypatch: pytest.MonkeyPatch,
):
    imprint = imprint_store.save_imprint(
        "u1",
        7,
        status="active",
        guardian_name="Auri",
        preferred_name="Friend",
        style="playful-dry",
    )
    imprint_store.activate_imprint(imprint.id)

    active_persona = persona_store.set_persona(
        "u1",
        7,
        body="Active persona text.",
        source="user",
    )
    override_persona = persona_store.create_persona(
        "u1",
        7,
        "thread",
        "Thread override persona text.",
    )

    monkeypatch.setattr(
        chat_completion_service.dependencies,
        "chatlog_db",
        SimpleNamespace(
            get_chat_thread=lambda thread_id: {
                "id": thread_id,
                "user_id": "u1",
                "project_id": 7,
                "thread_config": {
                    "providerId": "groq",
                    "modelId": "runtime-model",
                    "inferenceMode": "fast",
                    "retrievalSource": "project",
                    "personaId": str(override_persona.id),
                },
                "active_profile_id": None,
            },
            list_messages=lambda thread_id, limit, offset: [
                {"id": 1, "role": "user", "content": "What changed?"}
            ],
        ),
        raising=False,
    )

    task = ChatCompletionTask(
        user_id="local", thread_id=1, max_context=50, depth_mode="normal"
    )

    (
        messages_for_llm,
        _provider,
        _model,
        bundle,
        _trace,
    ) = await chat_completion_service.build_messages_for_llm(task)

    assert messages_for_llm[0]["role"] == "system"
    system_content = messages_for_llm[0]["content"]
    assert GUARDIAN_ROLE_PROMPT.strip() in system_content
    assert "=== BASE SYSTEM ===" in system_content
    assert "=== IMPRINT_ZERO ===" in system_content
    assert "Auri" in system_content
    assert "=== PERSONA ===" in system_content
    assert "Thread override persona text." in system_content
    assert "Active persona text." not in system_content

    prompt_meta = bundle["_prompt_meta"]
    assert prompt_meta["resolved_imprint_source"] == "active_scope"
    assert prompt_meta["resolved_persona_source"] == "request_override"
    assert prompt_meta["resolved_persona_id"] == override_persona.id
    assert prompt_meta["persona_has_body"] is True
    assert persona_store.get_active_persona("u1", 7).id == active_persona.id


@pytest.mark.asyncio
@pytest.mark.parametrize("builder_unavailable", [True, False])
async def test_build_messages_for_llm_keeps_guardian_role_on_prompt_fallback(
    _runtime_prompt_setup,
    monkeypatch: pytest.MonkeyPatch,
    builder_unavailable: bool,
):
    def broken_prompt_builder(**_kwargs):
        raise RuntimeError("synthetic prompt assembly error")

    monkeypatch.setattr(
        chat_completion_service,
        "build_guardian_system_prompt",
        None if builder_unavailable else broken_prompt_builder,
    )

    task = ChatCompletionTask(
        user_id="local", thread_id=1, max_context=50, depth_mode="normal"
    )
    messages, _provider, _model, _bundle, _trace = (
        await chat_completion_service.build_messages_for_llm(task)
    )

    assert messages[0] == {"role": "system", "content": GUARDIAN_ROLE_PROMPT}
    assert messages[-1] == {"role": "user", "content": "What changed?"}


@pytest.mark.asyncio
async def test_build_messages_for_llm_propagates_prompt_deadline(
    _runtime_prompt_setup,
    monkeypatch: pytest.MonkeyPatch,
):
    deadline = AcceptedChatTaskDeadlineExceeded()

    def expired_prompt_builder(**_kwargs):
        raise deadline

    monkeypatch.setattr(
        chat_completion_service, "build_guardian_system_prompt", expired_prompt_builder
    )
    task = ChatCompletionTask(
        user_id="local", thread_id=1, max_context=50, depth_mode="normal"
    )

    with pytest.raises(AcceptedChatTaskDeadlineExceeded) as raised:
        await chat_completion_service.build_messages_for_llm(task)
    assert raised.value is deadline


@pytest.mark.parametrize(
    ("identity_context", "expected_present", "expected_absent"),
    [
        (
            {
                "preferred_name": "Harbor",
                "profession": "Engineer",
                "guardian_name": "Aurelia",
            },
            [
                "User preferred name: Harbor",
                "User profession: Engineer",
                "Assistant name: Aurelia",
            ],
            [],
        ),
        (
            {"preferred_name": "Harbor"},
            ["User preferred name: Harbor"],
            ["User profession:", "Assistant name:"],
        ),
        (
            {},
            [],
            [
                "User preferred name:",
                "User profession:",
                "Assistant name:",
            ],
        ),
    ],
)
def test_build_guardian_system_prompt_injects_identity_lines(
    monkeypatch: pytest.MonkeyPatch,
    identity_context,
    expected_present,
    expected_absent,
):
    monkeypatch.setattr(
        system_prompt_builder,
        "resolve_imprint",
        lambda *args, **kwargs: ResolvedImprint(
            source="system_default",
            imprint_id=None,
            user_id="user-1",
            project_id=None,
            guardian_name=None,
            preferred_name=None,
            style=None,
            grammar_prefs={},
            metrics={},
            heat_score=None,
        ),
    )
    monkeypatch.setattr(
        system_prompt_builder,
        "resolve_persona",
        lambda *args, **kwargs: ResolvedPersona(
            source="system_default",
            persona_id=None,
            user_id="user-1",
            project_id=None,
            body="",
            record_source="system_default",
        ),
    )
    monkeypatch.setattr(
        system_prompt_builder,
        "get_docs_for",
        lambda *args, **kwargs: [],
    )

    prompt, meta = system_prompt_builder.build_guardian_system_prompt(
        user_id="user-1",
        project_id=None,
        depth="normal",
        bundle={},
        identity_context=identity_context,
    )

    for needle in expected_present:
        assert needle in prompt
    for needle in expected_absent:
        assert needle not in prompt
    assert "undefined" not in prompt
    assert "null" not in prompt
    assert meta["estimated_tokens_total"] > 0


def test_run_chat_completion_task_injects_identity_context_into_fresh_thread(
    _runtime_prompt_setup,
    monkeypatch: pytest.MonkeyPatch,
):
    captured: dict[str, object] = {}

    def _capture_build_guardian_system_prompt(**kwargs):
        captured.update(kwargs)
        return (
            "system prompt",
            {
                "estimated_tokens": 1,
                "resolved_persona_id": None,
                "persona_has_body": False,
            },
        )

    monkeypatch.setattr(
        chat_completion_service,
        "build_guardian_system_prompt",
        _capture_build_guardian_system_prompt,
    )
    monkeypatch.setattr(
        chat_completion_service,
        "chat_with_ai",
        lambda *args, **kwargs: "assistant answer",
    )

    task = ChatCompletionTask(
        user_id="local",
        thread_id=1,
        max_context=50,
        depth_mode="normal",
        preferred_name="Harbor",
        profession="Engineer",
        guardian_name="Aurelia",
    )

    result = chat_completion_service.run_chat_completion_task(
        task,
        persist_assistant_message=False,
    )

    assert "message_id" not in result
    assert captured["identity_context"] == {
        "preferred_name": "Harbor",
        "profession": "Engineer",
        "guardian_name": "Aurelia",
    }
