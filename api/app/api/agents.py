from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_student_team
from app.database import get_db
from app.models import AgentPersona, User
from app.schemas.chat import ChatIn
from app.services.agent_runtime import run_chat

router = APIRouter(prefix="/agent", tags=["agent"])


def _validate_role(db: Session, role_code: str | None) -> str | None:
    if role_code is None:
        return None
    if role_code == "dispatcher":
        return None  # 点调度者头像 = 自动路由
    exists = (
        db.query(AgentPersona)
        .filter(AgentPersona.role_code == role_code, AgentPersona.status == "enabled")
        .first()
    )
    if exists is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"未知角色: {role_code}")
    return role_code


@router.post("/chat")
def chat(
    body: ChatIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """对话（调度者自动路由）+ 指定角色咨询（role_code 非空时），SSE 流式返回。"""
    team = get_student_team(db, user)
    forced = _validate_role(db, body.role_code)

    async def gen():
        async for chunk in run_chat(db, user, team, body.message, body.session_id, forced):
            yield chunk

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
