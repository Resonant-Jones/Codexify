"""PostgreSQL compatibility across both Lens recovery boundaries."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from alembic import command
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from guardian.cognition.system_profiles import store
from tests.migration.test_persona_profile_manifest_binding_migration import (
    _insert_user,
    temporary_postgres,
)

PARENT = "d7a4e912c6b0"
REVISION = "4f89a1c72e6d"


def test_expand_rollback_and_historical_reader_guard(temporary_postgres):
    config, dsn = temporary_postgres
    command.upgrade(config, PARENT)
    engine = create_engine(dsn)

    store._set_session_factory(sessionmaker(bind=engine))
    try:
        with engine.begin() as conn:
            _insert_user(conn, "lens-owner")
        old = store.create_persona_profile(
            profile_id="lens-old",
            account_id="lens-owner",
            name="Prior",
            system_prompt="Historical character.",
            model_provider="local",
            model_id="prior",
            temperature=0.4,
        )
        command.upgrade(config, REVISION)
        command.downgrade(config, PARENT)
        assert store.get_persona_profile_by_id(old.id, account_id="lens-owner") == old
        command.upgrade(config, REVISION)
        with pytest.raises(IntegrityError), engine.begin() as conn:
            conn.execute(
                text("UPDATE persona_profiles SET temperature=NULL WHERE id='lens-old'")
            )
        authored = store.authored_manifest_dict(old.manifest)
        authored.update(apiVersion="codexify.persona/v2", model={"intent": "INHERIT"})
        inherited = store.update_persona_profile(
            old.id,
            account_id="lens-owner",
            manifest=authored,
            expected_revision=1,
        )
        assert (
            inherited.model_provider,
            inherited.model_id,
            inherited.temperature,
        ) == (None, None, None)
        authored["model"] = {
            "intent": "EXPLICIT",
            "provider": "local",
            "model": "prior",
            "temperature": 0.4,
        }
        store.update_persona_profile(
            old.id, account_id="lens-owner", manifest=authored, expected_revision=2
        )
        # The current tuple is fully populated. History alone prohibits downgrade.
        with pytest.raises(RuntimeError, match="Historical Lens revisions"):
            command.downgrade(config, PARENT)
        with engine.begin() as conn:
            assert (
                conn.scalar(text("SELECT version_num FROM alembic_version")) == REVISION
            )
            conn.execute(
                text(
                    "ALTER TABLE persona_profile_revisions ADD CONSTRAINT lens_recovery_v1_writes "
                    "CHECK (api_version = 'codexify.persona/v1') NOT VALID"
                )
            )
        authored["prompt"]["systemPrompt"] = "Suspended write."
        with pytest.raises(ValueError, match="writes_suspended"):
            store.update_persona_profile(
                old.id, account_id="lens-owner", manifest=authored, expected_revision=3
            )
        assert (
            store.get_persona_profile_by_id(
                old.id, account_id="lens-owner"
            ).current_revision
            == 3
        )
        assert (
            store.get_persona_profile_revision_manifest(
                old.id, account_id="lens-owner", revision=1
            )
            == old.manifest
        )
        assert (
            store.get_persona_profile_revision_manifest(
                old.id, account_id="lens-owner", revision=2
            )
            == inherited.manifest
        )
    finally:
        store._set_session_factory(None)
        engine.dispose()


def test_two_editors_with_the_same_base_append_one_revision(temporary_postgres):
    config, dsn = temporary_postgres
    command.upgrade(config, REVISION)
    engine = create_engine(dsn)
    store._set_session_factory(sessionmaker(bind=engine))
    try:
        with engine.begin() as conn:
            _insert_user(conn, "lens-owner")
        manifest = {
            "apiVersion": "codexify.persona/v2",
            "profileIdentity": "lens-race",
            "identity": {"name": "Lens"},
            "prompt": {"systemPrompt": "Original."},
            "model": {"intent": "INHERIT"},
        }
        original = store.create_persona_profile(
            manifest=manifest, account_id="lens-owner"
        )
        ready = Barrier(2)

        def save(prompt):
            ready.wait(timeout=10)
            try:
                return store.update_persona_profile(
                    original.id,
                    account_id="lens-owner",
                    expected_revision=1,
                    manifest={**manifest, "prompt": {"systemPrompt": prompt}},
                )
            except ValueError as error:
                assert str(error) == "persona_profile_revision_conflict"
                return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(save, ("First draft.", "Second draft.")))
        (winner,) = (outcome for outcome in outcomes if outcome is not None)
        assert winner.current_revision == 2
        assert winner == store.get_persona_profile_by_id(
            original.id, account_id="lens-owner"
        )
        assert original.manifest == store.get_persona_profile_revision_manifest(
            original.id, account_id="lens-owner", revision=1
        )
        assert (
            store.get_persona_profile_revision_manifest(
                original.id, account_id="lens-owner", revision=3
            )
            is None
        )
    finally:
        store._set_session_factory(None)
        engine.dispose()
