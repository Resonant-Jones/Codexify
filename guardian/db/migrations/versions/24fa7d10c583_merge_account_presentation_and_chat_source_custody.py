"""Join published account presentation with main's accepted chat source custody."""

revision = "24fa7d10c583"
down_revision = ("b7e6c4a29013", "e4b7c2d9a601")
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Record convergence without DDL or data changes."""


def downgrade() -> None:
    """Separate the branch markers without DDL or data changes."""
