"""Scope manual assessment receipts to a group and requesting student."""
import sqlalchemy as sa

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    columns = {col["name"] for col in inspector.get_columns("progress_snapshot")}
    if "request_user_id" not in columns:
        op.add_column("progress_snapshot", sa.Column("request_user_id", sa.BigInteger()))
    if "request_key" not in columns:
        op.add_column("progress_snapshot", sa.Column("request_key", sa.String(36)))
    if "uq_progress_request" not in {idx["name"] for idx in inspector.get_indexes("progress_snapshot")}:
        op.create_index("uq_progress_request", "progress_snapshot", ["team_id", "request_user_id", "request_key"], unique=True)


def downgrade():
    op.drop_index("uq_progress_request", table_name="progress_snapshot")
    op.drop_column("progress_snapshot", "request_key")
    op.drop_column("progress_snapshot", "request_user_id")
