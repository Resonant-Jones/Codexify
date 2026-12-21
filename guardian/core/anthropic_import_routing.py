"""Owner-scoped Claude Project identity and lifecycle routing.

Source labels are display hints only. A binding is keyed by the importing
account, provider, logical source, and exact source Project ID.
"""

from __future__ import annotations

from dataclasses import dataclass

ANTHROPIC_PROVIDER = "anthropic"
ANTHROPIC_LOGICAL_SOURCE = "anthropic-account-export-v1"


class AnthropicProjectPlacementConflict(RuntimeError):
    """A source Project binding is inconsistent or crosses an owner boundary."""


@dataclass(frozen=True)
class AnthropicProjectBinding:
    project_id: int | None
    status: str
    created: bool = False


def _validate_token(value: str, name: str, *, maximum: int = 255) -> str:
    if (
        not isinstance(value, str)
        or not value
        or value != value.strip()
        or len(value) > maximum
    ):
        raise AnthropicProjectPlacementConflict(f"Invalid Anthropic {name}")
    return value


def _binding_row(cur, *, user_id: str, logical_source: str, source_project_id: str):
    cur.execute(
        """SELECT project_id FROM imported_project_bindings
        WHERE user_id = %s AND provider = %s AND logical_source = %s
          AND source_project_id = %s
        FOR UPDATE""",
        (user_id, ANTHROPIC_PROVIDER, logical_source, source_project_id),
    )
    return cur.fetchone()


def _bound_project(cur, *, user_id: str, project_id: int) -> dict | None:
    cur.execute(
        """SELECT id, user_id, name, system_role, archived_at
        FROM projects WHERE id = %s FOR KEY SHARE""",
        (project_id,),
    )
    project = cur.fetchone()
    if project is None:
        return None
    if str(project["user_id"]) != str(user_id) or project["system_role"] is not None:
        raise AnthropicProjectPlacementConflict(
            "Anthropic Project binding does not resolve to an owned ordinary Project"
        )
    return project


def _project_name(cur, *, user_id: str, display_name: str, source_project_id: str) -> int:
    base = display_name.strip() if isinstance(display_name, str) else ""
    if not base:
        base = f"Claude Project {source_project_id[:8]}"
    base = base[:255]
    suffix_base = f" (Claude {source_project_id[-8:]})"
    for index in range(1, 101):
        if index == 1:
            candidate = base
        elif index == 2:
            candidate = f"{base[: 255 - len(suffix_base)]}{suffix_base}"
        else:
            suffix = f"{suffix_base[:-1]} {index})"
            candidate = f"{base[: 255 - len(suffix)]}{suffix}"
        cur.execute(
            """INSERT INTO projects (user_id, name, description)
            VALUES (%s, %s, %s)
            ON CONFLICT (user_id, name) DO NOTHING
            RETURNING id""",
            (user_id, candidate, "Imported from Claude Projects"),
        )
        row = cur.fetchone()
        if row is not None:
            return int(row["id"])
    raise AnthropicProjectPlacementConflict(
        "Could not allocate a distinct owner-scoped Claude Project"
    )


def ensure_anthropic_project_binding(
    chatlog_db,
    *,
    user_id: str,
    logical_source: str = ANTHROPIC_LOGICAL_SOURCE,
    source_project_id: str,
    display_name: str,
) -> AnthropicProjectBinding:
    """Create or read one mapping without adopting by name or reviving a tombstone."""
    source_project_id = _validate_token(source_project_id, "Project ID")
    logical_source = _validate_token(logical_source, "logical source")
    user_id = _validate_token(str(user_id), "account ID")

    with chatlog_db._connect() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT id FROM users WHERE id = %s FOR NO KEY UPDATE",
            (user_id,),
        )
        if cur.fetchone() is None:
            raise AnthropicProjectPlacementConflict("Import account does not exist")

        row = _binding_row(
            cur,
            user_id=user_id,
            logical_source=logical_source,
            source_project_id=source_project_id,
        )
        if row is not None:
            if row["project_id"] is None:
                return AnthropicProjectBinding(None, "deleted")
            project = _bound_project(
                cur, user_id=user_id, project_id=int(row["project_id"])
            )
            if project is None:
                # The FK should null this on delete; fail closed if the schema
                # or a restored database is inconsistent instead of recreating.
                raise AnthropicProjectPlacementConflict(
                    "Anthropic Project tombstone is inconsistent"
                )
            if project["archived_at"] is not None:
                return AnthropicProjectBinding(int(project["id"]), "archived")
            return AnthropicProjectBinding(int(project["id"]), "active")

        project_id = _project_name(
            cur,
            user_id=user_id,
            display_name=display_name,
            source_project_id=source_project_id,
        )
        cur.execute(
            """INSERT INTO imported_project_bindings
            (user_id, provider, logical_source, source_project_id, project_id)
            VALUES (%s, %s, %s, %s, %s)""",
            (
                user_id,
                ANTHROPIC_PROVIDER,
                logical_source,
                source_project_id,
                project_id,
            ),
        )
        return AnthropicProjectBinding(project_id, "active", created=True)


def resolve_anthropic_project_binding(
    chatlog_db,
    *,
    user_id: str,
    logical_source: str = ANTHROPIC_LOGICAL_SOURCE,
    source_project_id: str,
) -> AnthropicProjectBinding:
    """Resolve only an existing exact owner/source identity; never create by chat metadata."""
    source_project_id = _validate_token(source_project_id, "Project ID")
    logical_source = _validate_token(logical_source, "logical source")
    user_id = _validate_token(str(user_id), "account ID")
    with chatlog_db._connect() as conn, conn.cursor() as cur:
        row = _binding_row(
            cur,
            user_id=user_id,
            logical_source=logical_source,
            source_project_id=source_project_id,
        )
        if row is None:
            return AnthropicProjectBinding(None, "unresolved")
        if row["project_id"] is None:
            return AnthropicProjectBinding(None, "deleted")
        project = _bound_project(
            cur, user_id=user_id, project_id=int(row["project_id"])
        )
        if project is None:
            return AnthropicProjectBinding(None, "deleted")
        if project["archived_at"] is not None:
            return AnthropicProjectBinding(None, "archived")
        return AnthropicProjectBinding(int(project["id"]), "active")
