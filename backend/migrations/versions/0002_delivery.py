"""Durable delivery, request deduplication and independent background jobs."""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def delivery():
    return [
        sa.Column("request_key", sa.String(100)),
        sa.Column("published", sa.Float()),
        sa.Column("next_publish", sa.Float(), nullable=False, server_default="0"),
        sa.Column("deliveries", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duplicates", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("finished", sa.Float()),
    ]


def upgrade():
    for name in ("remaining", "days"):
        op.add_column("sim_lease", sa.Column(name, sa.Integer(), nullable=False, server_default="0"))
    for column in delivery():
        op.add_column("command_inbox", column)
    op.create_table(
        "jobs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("created", sa.Float(), nullable=False),
        sa.Column("user_id", sa.String(40)),
        sa.Column("kind", sa.String(28), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("result", sa.JSON()),
        sa.Column("error", sa.Text()),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("token", sa.String(40)),
        sa.Column("lease_until", sa.Float(), nullable=False),
        *delivery(),
    )
    for name in ("command_inbox", "jobs"):
        op.create_index(f"uq_{name}_request", name, ["user_id", "request_key"], unique=True)
        op.create_index(f"ix_{name}_dispatch", name, ["status", "next_publish", "id"])


def downgrade():
    for name in ("remaining", "days"):
        op.drop_column("sim_lease", name)
    op.drop_table("jobs")
    op.drop_index("ix_command_inbox_dispatch", table_name="command_inbox")
    op.drop_index("uq_command_inbox_request", table_name="command_inbox")
    for column in reversed(delivery()):
        op.drop_column("command_inbox", column.name)
