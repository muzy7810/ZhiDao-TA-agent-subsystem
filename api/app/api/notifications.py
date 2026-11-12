from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_teaching_team, require_roles
from app.database import get_db
from app.models import Notification, NotificationRead, OperationLog, Team, TeamMember, User

router = APIRouter(tags=["notifications"])


class SendNotification(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=5000)
    request_key: UUID | None = None


def delivery_result(db, row):
    return {"id": row.id, "recipients": db.query(NotificationRead).filter_by(notification_id=row.id).count()}


@router.post("/teams/{team_id}/notify", status_code=201)
def send(team_id: int, body: SendNotification, user: User = Depends(require_roles("teacher", "ta")), db: Session = Depends(get_db)):
    get_teaching_team(db, user, team_id)
    key = str(body.request_key) if body.request_key else None

    def existing():
        if key:
            row = db.query(Notification).filter_by(sender_id=user.id, request_key=key).first()
            if row and (row.team_id != team_id or row.title != body.title or row.content != body.content):
                raise HTTPException(409, "同一发送凭据的内容已变化，请重新确认发送")
            return row

    row = existing()
    if row:
        return delivery_result(db, row)
    recipients = [r[0] for r in db.query(TeamMember.student_id).join(User, TeamMember.student_id == User.id)
                  .filter(TeamMember.team_id == team_id, User.role == "student", User.status == "active").all()]
    if not recipients:
        raise HTTPException(400, "该组没有可接收提醒的学生")
    row = Notification(team_id=team_id, sender_id=user.id, title=body.title, content=body.content, request_key=key)
    try:
        db.add(row)
        db.flush()
        for recipient in recipients:
            db.add(NotificationRead(notification_id=row.id, user_id=recipient))
        db.add(OperationLog(user_id=user.id, action="notification_send", target=f"notification:{row.id}",
                            detail={"team_id": team_id, "recipient_count": len(recipients)}))
        db.commit()
    except IntegrityError:
        db.rollback()
        row = existing()
        if row is None:
            raise HTTPException(409, "收件人名单已变化，请刷新后重试") from None
    return delivery_result(db, row)


@router.get("/notifications/unread-count")
def unread_count(user: User = Depends(require_roles("student")), db: Session = Depends(get_db)):
    return {"unread_count": db.query(NotificationRead).filter_by(user_id=user.id, read_at=None).count()}


@router.get("/notifications")
def inbox(team_id: int | None = None, unread_only: bool = False, page: int = Query(1, ge=1),
          notification_id: int | None = Query(None, ge=1),
          page_size: int = Query(20, ge=1, le=100), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    current_team_id = None
    if user.role == "student":
        member = db.query(TeamMember.team_id).filter_by(student_id=user.id).order_by(TeamMember.id).first()
        current_team_id = member.team_id if member else None
        query = db.query(Notification, NotificationRead).join(NotificationRead).filter(NotificationRead.user_id == user.id)
        if team_id is not None:
            query = query.filter(Notification.team_id == team_id)
        if notification_id is not None:
            query = query.filter(Notification.id == notification_id)
        if unread_only:
            query = query.filter(NotificationRead.read_at.is_(None))
        total = query.count()
        pairs = query.order_by(Notification.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
        rows = [(n, r.read_at) for n, r in pairs]
    elif user.role in {"teacher", "ta"}:
        if team_id is not None:
            get_teaching_team(db, user, team_id)
        query = db.query(Notification).join(Team, Team.id == Notification.team_id)
        if team_id is not None:
            query = query.filter(Notification.team_id == team_id)
        if notification_id is not None:
            query = query.filter(Notification.id == notification_id)
        if user.role == "ta":
            query = query.filter(Team.ta_id == user.id)
        total = query.count()
        rows = [(n, None) for n in query.order_by(Notification.id.desc()).offset((page - 1) * page_size).limit(page_size).all()]
    else:
        raise HTTPException(403, "提醒功能面向学生、教师与助教")
    student = user.role == "student"
    # Historical recipients retain their message, not current details of a former team.
    visible_team_ids = {n.team_id for n, _ in rows if not student or n.team_id == current_team_id}
    team_labels = {t.id: (t.team_no, t.name) for t in db.query(Team).filter(Team.id.in_(visible_team_ids))}
    sender_ids = {n.sender_id for n, _ in rows}
    sender_names = {u.id: u.real_name for u in db.query(User).filter(User.id.in_(sender_ids))}
    counts = {}
    if not student and rows:
        counts = {
            nid: (recipients, seen) for nid, recipients, seen in db.query(
                NotificationRead.notification_id, func.count(NotificationRead.id), func.count(NotificationRead.read_at),
            ).filter(NotificationRead.notification_id.in_([n.id for n, _ in rows]))
            .group_by(NotificationRead.notification_id)
        }
    items = []
    for n, read in rows:
        team_no, team_name = team_labels.get(n.team_id, (None, None))
        item = {"id": n.id, "team_id": n.team_id, "team_no": team_no, "team_name": team_name,
                "title": n.title, "content": n.content, "sender_name": sender_names.get(n.sender_id),
                "created_at": n.created_at.isoformat() + "Z", "read_at": read.isoformat() + "Z" if read else None}
        if student:
            item["current_team"] = n.team_id == current_team_id
        else:
            item["recipients"], item["read_count"] = counts.get(n.id, (0, 0))
        items.append(item)
    return {"total": total, "items": items}


@router.patch("/notifications/{notification_id}/read")
def read(notification_id: int, user: User = Depends(require_roles("student")), db: Session = Depends(get_db)):
    row = db.query(NotificationRead).filter_by(notification_id=notification_id, user_id=user.id).first()
    if row is None:
        raise HTTPException(404, "提醒不存在")
    if row.read_at is None:
        db.query(NotificationRead).filter_by(id=row.id, read_at=None).update(
            {"read_at": datetime.now(timezone.utc).replace(tzinfo=None)}, synchronize_session=False)
        db.commit()
        db.refresh(row)
    return {"id": notification_id, "read_at": row.read_at.isoformat() + "Z"}
