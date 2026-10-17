"""0002: team 表增加 repo_url 字段（代码感知模块，组内共享 Git 仓库地址）

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-14
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 幂等：0001 按最新模型 create_all 建表，全新库上 repo_url 可能已存在
    cols = [c["name"] for c in sa.inspect(op.get_bind()).get_columns("team")]
    if "repo_url" not in cols:
        op.add_column("team", sa.Column("repo_url", sa.String(length=500), nullable=True))


def downgrade() -> None:
    cols = [c["name"] for c in sa.inspect(op.get_bind()).get_columns("team")]
    if "repo_url" in cols:
        op.drop_column("team", "repo_url")
