"""Real Alembic proof for structured admissions on the existing import job."""

# The shared pytest fixture is imported from its owning migration module.
# Its argument name intentionally matches the imported fixture's registered name.
# ruff: noqa: F811

from __future__ import annotations

import pytest
from alembic import command
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from tests.migration.test_persona_profile_manifest_binding_migration import (
    _insert_user,
    temporary_postgres,  # noqa: F401 - imported pytest fixture
)

PARENT = "fb390e27d614"
REVISION = "c1a2b3d4e5f6"


def test_upgrade_preserves_archive_jobs_enforces_structured_identity_and_guards_downgrade(
    temporary_postgres,
):
    config, dsn = temporary_postgres
    engine = create_engine(dsn)
    try:
        command.upgrade(config, PARENT)
        with engine.begin() as conn:
            _insert_user(conn, "a")
            _insert_user(conn, "b")
            conn.execute(
                text(
                    "INSERT INTO openai_account_import_jobs "
                    "(id,user_id,source_system,status,staging_locator,total_file_count,total_byte_count) "
                    "VALUES ('legacy','a','openai','receiving','legacy/a',1,0)"
                )
            )
            legacy_before = dict(
                conn.execute(
                    text("SELECT * FROM openai_account_import_jobs WHERE id='legacy'")
                )
                .mappings()
                .one()
            )

        for _ in range(2):
            command.upgrade(config, REVISION)
            with engine.connect() as conn:
                assert (
                    conn.scalar(text("SELECT version_num FROM alembic_version"))
                    == REVISION
                )
                legacy_after = dict(
                    conn.execute(
                        text(
                            "SELECT * FROM openai_account_import_jobs WHERE id='legacy'"
                        )
                    )
                    .mappings()
                    .one()
                )
                for column, value in legacy_before.items():
                    assert legacy_after[column] == value

            invalid_inserts = (
                (
                    "INSERT INTO openai_account_import_jobs "
                    "(id,user_id,source_system,status,staging_locator,total_file_count,total_byte_count) "
                    "VALUES ('bad-a','a','notion','queued','x',0,0)"
                ),
                (
                    "INSERT INTO openai_account_import_jobs "
                    "(id,user_id,source_system,structured_admission_key,status,staging_locator,total_file_count,total_byte_count) "
                    "VALUES ('bad-b','a','notion','key-b','queued','x',1,0)"
                ),
                (
                    "INSERT INTO openai_account_import_jobs "
                    "(id,user_id,source_system,structured_admission_key,status,staging_locator,total_file_count,total_byte_count) "
                    "VALUES ('bad-c','a','openai','key-c','receiving','x',1,0)"
                ),
            )
            for statement in invalid_inserts:
                with pytest.raises(IntegrityError), engine.begin() as conn:
                    conn.execute(text(statement))

            with engine.begin() as conn:
                conn.execute(
                    text(
                        "INSERT INTO openai_account_import_jobs "
                        "(id,user_id,source_system,structured_admission_key,status,staging_locator,total_file_count,total_byte_count) "
                        "VALUES ('structured','a','notion','same-key','queued','structured/a',0,0)"
                    )
                )
            with pytest.raises(IntegrityError), engine.begin() as conn:
                conn.execute(
                    text(
                        "INSERT INTO openai_account_import_jobs "
                        "(id,user_id,source_system,structured_admission_key,status,staging_locator,total_file_count,total_byte_count) "
                        "VALUES ('duplicate','a','notion','same-key','queued','structured/b',0,0)"
                    )
                )

            with pytest.raises(RuntimeError, match="Refusing to discard"):
                command.downgrade(config, PARENT)
            with engine.connect() as conn:
                assert (
                    conn.scalar(text("SELECT version_num FROM alembic_version"))
                    == REVISION
                )

            with engine.begin() as conn:
                conn.execute(
                    text(
                        "DELETE FROM openai_account_import_jobs WHERE source_system='notion'"
                    )
                )
            command.downgrade(config, PARENT)
            assert "structured_admission_key" not in {
                column["name"]
                for column in inspect(engine).get_columns("openai_account_import_jobs")
            }
            command.upgrade(config, REVISION)
        with engine.connect() as conn:
            assert (
                conn.scalar(
                    text(
                        "SELECT count(*) FROM openai_account_import_jobs WHERE id='legacy'"
                    )
                )
                == 1
            )
    finally:
        engine.dispose()
