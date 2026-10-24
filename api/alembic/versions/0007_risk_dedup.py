"""同组同类型只保留一个open风险，数据库保护并发扫描。"""
from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = depends_on = None


def upgrade():
    indexes = {i["name"] for i in sa.inspect(op.get_bind()).get_indexes("risk_record")}
    if "uq_open_team_risk" not in indexes:
        op.create_index("uq_open_team_risk", "risk_record", ["team_id", "risk_type"], unique=True,
                        postgresql_where=sa.text("status = 'open'"), sqlite_where=sa.text("status = 'open'"))


def downgrade():
    op.drop_index("uq_open_team_risk", table_name="risk_record")
