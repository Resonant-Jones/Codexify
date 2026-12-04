"""Join unchanged account presentation and Project memory policy histories."""

revision = "57d4c1a98e26"
down_revision = ("24fa7d10c583", "8db7efa11401")
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Record convergence without DDL or data changes."""


def downgrade() -> None:
    """Separate the branch markers without DDL or data changes."""
