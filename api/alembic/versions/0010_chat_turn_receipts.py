"""Durable receipts for atomically committed chat turns."""
import sqlalchemy as sa

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = depends_on = None


def upgrade():
    # The historical initial revision reflects current metadata for new databases.
    if sa.inspect(op.get_bind()).has_table("chat_turn_receipt"):
        return
    op.create_table(
        "chat_turn_receipt",
        sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("user.id"), primary_key=True),
        sa.Column("team_id", sa.BigInteger(), sa.ForeignKey("team.id"), primary_key=True),
        sa.Column("request_key", sa.String(36), primary_key=True),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("session_id", sa.BigInteger(), sa.ForeignKey("chat_session.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_chat_turn_receipt_session_id", "chat_turn_receipt", ["session_id"])


def downgrade():
    op.drop_table("chat_turn_receipt")
