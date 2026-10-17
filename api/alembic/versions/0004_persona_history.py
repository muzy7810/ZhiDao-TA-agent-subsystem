"""0004: 新增 agent_persona_history 表（人设卡版本历史，#20 人设卡管理）

每次 PUT 保存人设卡时记录一个曾生效版本（v1 起完整连续），
当前 agent_persona 行 = 最新版；历史用于回看与后续回滚。
迁移编号 0003 仍预留给站内提醒 notification 表（docs/06 M3）。

Revision ID: 0004
Revises: 0002
Create Date: 2026-10-17
"""
import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 幂等：0001 按最新模型 create_all 建表，全新库上本表可能已存在
    insp = sa.inspect(op.get_bind())
    if "agent_persona_history" in insp.get_table_names():
        return
    # 与模型 BigIntPK 一致：SQLite 用 INTEGER 主键（rowid 自增），PG 用 BIGINT
    big_int_pk = sa.Integer().with_variant(sa.BigInteger(), "postgresql")
    op.create_table(
        "agent_persona_history",
        sa.Column("id", big_int_pk, autoincrement=True, nullable=False),
        sa.Column("persona_id", sa.BigInteger(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("role_name", sa.String(length=50), nullable=False),
        sa.Column("description", sa.String(length=200), nullable=False),
        sa.Column("system_prompt", sa.Text(), nullable=False),
        sa.Column("tools", sa.JSON(), nullable=True),
        sa.Column("updated_by", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["persona_id"], ["agent_persona.id"]),
        sa.UniqueConstraint("persona_id", "version", name="uq_persona_version"),
    )
    op.create_index("ix_agent_persona_history_persona_id", "agent_persona_history", ["persona_id"])


def downgrade() -> None:
    op.drop_index("ix_agent_persona_history_persona_id", table_name="agent_persona_history")
    op.drop_table("agent_persona_history")
