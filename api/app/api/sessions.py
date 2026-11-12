from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_student_team
from app.database import get_db
from app.models import AgentPersona, ChatMessage, ChatSession, Team, User
from app.schemas.chat import SessionPatchIn

router = APIRouter(prefix="/sessions", tags=["sessions"])


class MessageOut(BaseModel):
    id: int
    sender: str
    agent_role: str | None
    role_name: str | None = None
    route_source: str | None
    content: str
    created_at: str


class SessionOut(BaseModel):
    id: int
    title: str
    last_role: str | None
    status: str
    created_by: str
    updated_at: str


@router.get("")
def list_sessions(
    include_archived: bool = True,
    keyword: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """本组会话列表（组内共享）。?keyword= 按标题或消息内容检索（仅本组范围）。"""
    team = get_student_team(db, user)
    q = db.query(ChatSession).filter(ChatSession.team_id == team.id)
    if not include_archived:
        q = q.filter(ChatSession.status == "active")
    sessions = q.order_by(ChatSession.updated_at.desc()).all()

    if keyword and keyword.strip():
        kw = keyword.strip()
        # 标题命中优先；再补消息内容命中（仍限本组会话，防跨组探测）
        hit_ids = {s.id for s in sessions if kw in s.title}
        if sessions:
            msg_hits = (
                db.query(ChatMessage.session_id)
                .filter(
                    ChatMessage.session_id.in_([s.id for s in sessions]),
                    ChatMessage.content.contains(kw),
                )
                .distinct()
                .all()
            )
            hit_ids |= {m[0] for m in msg_hits}
        sessions = [s for s in sessions if s.id in hit_ids]

    user_ids = {s.user_id for s in sessions}
    users = {u.id: u.real_name or u.username for u in db.query(User).filter(User.id.in_(user_ids or {0}))}
    return [
        SessionOut(
            id=s.id,
            title=s.title,
            last_role=s.last_role,
            status=s.status,
            created_by=users.get(s.user_id, "未知"),
            updated_at=s.updated_at.isoformat(),
        ).model_dump()
        for s in sessions
    ]


def _member_team_of_session(db: Session, team: Team, session_id: int) -> ChatSession:
    s = db.get(ChatSession, session_id)
    if s is None or s.team_id != team.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "会话不存在")
    return s


@router.get("/{session_id}/messages")
def get_messages(
    session_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """会话历史（组内共享）。"""
    team = get_student_team(db, user)
    s = _member_team_of_session(db, team, session_id)
    msgs = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == s.id)
        .order_by(ChatMessage.id.asc())
        .all()
    )
    role_names = {p.role_code: p.role_name for p in db.query(AgentPersona).all()}
    role_names.setdefault("faq", "常见问题")
    return [
        MessageOut(
            id=m.id,
            sender=m.sender,
            agent_role=m.agent_role,
            role_name=("智导" if m.route_source == "clarify" else
                       f"{role_names.get('dispatcher', '调度者')} · 汇总"
                       if m.agent_role == "dispatcher" and m.route_source == "consult" else
                       role_names.get(m.agent_role) if m.agent_role else None),
            route_source=m.route_source,
            content=m.content,
            created_at=m.created_at.isoformat(),
        ).model_dump()
        for m in msgs
    ]


@router.patch("/{session_id}")
def patch_session(
    session_id: int,
    body: SessionPatchIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """归档 / 恢复会话。"""
    team = get_student_team(db, user)
    s = _member_team_of_session(db, team, session_id)
    s.status = body.status
    db.commit()
    return {"ok": True, "status": s.status}
