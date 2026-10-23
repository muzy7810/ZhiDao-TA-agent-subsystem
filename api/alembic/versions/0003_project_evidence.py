"""0003: 项目工期、任务书来源及源码上传版本；保留旧快照与仓库字段。
新增需求由用户授权扩展规划模块。合并前应核对远端是否已有 0003。
"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    insp = sa.inspect(op.get_bind())
    for table, column in [
        ("team", sa.Column("project_start_date", sa.Date(), nullable=True)),
        ("team", sa.Column("project_total_days", sa.Integer(), nullable=True)),
        ("task_book", sa.Column("source_metadata", sa.JSON(), nullable=True)),
    ]:
        if column.name not in {c["name"] for c in insp.get_columns(table)}:
            op.add_column(table, column)
    if "source_archive" in insp.get_table_names():
        return
    op.create_table(
        "source_archive",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True),
        sa.Column("team_id", sa.BigInteger(), sa.ForeignKey("team.id"), nullable=False),
        sa.Column("filename", sa.String(200), nullable=False),
        sa.Column("storage_key", sa.String(100), nullable=False, unique=True),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("uploaded_by", sa.BigInteger(), sa.ForeignKey("user.id"), nullable=False),
        sa.Column("uploaded_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("features", sa.JSON(), nullable=False),
        sa.Column("net_lines_delta", sa.Integer(), nullable=False),
    )
    op.create_index("ix_source_archive_team_id", "source_archive", ["team_id"])


def downgrade():
    op.drop_index("ix_source_archive_team_id", table_name="source_archive")
    op.drop_table("source_archive")
    op.drop_column("task_book", "source_metadata")
    op.drop_column("team", "project_total_days")
    op.drop_column("team", "project_start_date")
