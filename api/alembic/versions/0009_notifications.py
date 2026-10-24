"""组消息正文与发送时固定收件记录，个人已读互不影响。"""
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = depends_on = None


def upgrade():
    from app.models import Notification, NotificationRead
    Notification.__table__.create(op.get_bind(), checkfirst=True)
    NotificationRead.__table__.create(op.get_bind(), checkfirst=True)


def downgrade():
    op.drop_table("notification_read")
    op.drop_table("notification")
