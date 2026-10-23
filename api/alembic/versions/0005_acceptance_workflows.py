"""Account token revocation and task approvals. 0003 remains reserved for teammate."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    if "auth_version" not in {c["name"] for c in sa.inspect(bind).get_columns("user")}:
        op.add_column(
            "user", sa.Column("auth_version", sa.Integer(), nullable=False, server_default="0")
        )
    if "task_request" not in sa.inspect(bind).get_table_names():
        op.create_table(
            "task_request",
            sa.Column(
                "id",
                sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
                primary_key=True,
                autoincrement=True,
            ),
            sa.Column("team_id", sa.BigInteger(), sa.ForeignKey("team.id"), nullable=False),
            sa.Column("applicant_id", sa.BigInteger(), sa.ForeignKey("user.id"), nullable=False),
            sa.Column("action", sa.String(20), nullable=False),
            sa.Column("payload", sa.JSON(), nullable=False),
            sa.Column("pending_key", sa.String(64), unique=True),
            sa.Column("status", sa.String(20), nullable=False),
            sa.Column("reviewer_id", sa.BigInteger()),
            sa.Column("reason", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("reviewed_at", sa.DateTime()),
        )
        op.create_index("ix_task_request_team_id", "task_request", ["team_id"])


def downgrade():
    op.drop_table("task_request")
    with op.batch_alter_table("user") as batch:
        batch.drop_column("auth_version")
