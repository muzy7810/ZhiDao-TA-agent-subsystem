"""同组同北京时间自然日只允许一个定时快照，手动快照不受影响。"""
from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"
branch_labels = depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    if "scheduled_day" not in {c["name"] for c in inspector.get_columns("progress_snapshot")}:
        op.add_column("progress_snapshot", sa.Column("scheduled_day", sa.Date(), nullable=True))
    if "uq_team_scheduled_day" not in {i["name"] for i in inspector.get_indexes("progress_snapshot")}:
        op.create_index("uq_team_scheduled_day", "progress_snapshot", ["team_id", "scheduled_day"], unique=True)


def downgrade():
    op.drop_index("uq_team_scheduled_day", table_name="progress_snapshot")
    with op.batch_alter_table("progress_snapshot") as batch:
        batch.drop_column("scheduled_day")
