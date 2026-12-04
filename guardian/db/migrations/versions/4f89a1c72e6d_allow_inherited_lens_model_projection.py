"""Allow an inherited Lens to project no inference settings."""

import sqlalchemy as sa
from alembic import op

revision = "4f89a1c72e6d"
down_revision = "d7a4e912c6b0"
branch_labels = None
depends_on = None

_CONSTRAINT = "persona_profiles_model_tuple_check"
_COLUMNS = ("model_provider", "model_id", "temperature")


def upgrade() -> None:
    for column in _COLUMNS:
        op.alter_column("persona_profiles", column, nullable=True)
    op.create_check_constraint(
        _CONSTRAINT,
        "persona_profiles",
        "(model_provider IS NULL AND model_id IS NULL AND temperature IS NULL) OR "
        "(model_provider IS NOT NULL AND model_id IS NOT NULL AND temperature IS NOT NULL)",
    )


def downgrade() -> None:
    connection = op.get_bind()
    # Serialize the compatibility check with both ordinary saves and restores.
    connection.execute(
        sa.text(
            "LOCK TABLE persona_profiles, persona_profile_revisions IN ACCESS EXCLUSIVE MODE"
        )
    )
    if connection.scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM persona_profile_revisions "
            "WHERE api_version <> 'codexify.persona/v1' OR "
            "manifest_json->>'apiVersion' IS DISTINCT FROM 'codexify.persona/v1')"
        )
    ):
        raise RuntimeError("Historical Lens revisions require a v2-capable reader")
    for column in _COLUMNS:
        op.alter_column("persona_profiles", column, nullable=False)
    op.drop_constraint(_CONSTRAINT, "persona_profiles", type_="check")
