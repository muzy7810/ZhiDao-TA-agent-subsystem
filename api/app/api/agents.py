from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_student_team
from app.database import get_db
from app.models import AgentPersona, User
from app.schemas.chat import ChatIn
from app.services.agent_runtime import run_chat, run_consult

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


def _validate_consult_roles(db: Session, consult_roles: list[str]) -> list[str]:
    """会诊角色校验：去重、剔除调度者（调度者只做汇总）、2-4 个启用角色。"""
    requested = [rc for rc in dict.fromkeys(consult_roles or []) if rc != "dispatcher"]
    if not requested:
        return []
    if len(requested) > 4:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "会诊最多勾选 4 个角色")
    if len(requested) < 2:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "会诊需勾选至少 2 个角色")
    return [rc for rc in (_validate_role(db, rc) for rc in requested) if rc is not None]


@router.post("/chat")
def chat(
    body: ChatIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """对话：自动路由 / 定向咨询（role_code）/ 多角色会诊（consult_roles ≥2），SSE 流式返回。"""
    team = get_student_team(db, user)
    consult_roles = _validate_consult_roles(db, body.consult_roles)
    forced = _validate_role(db, body.role_code)
    if forced and consult_roles:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "定向咨询与会诊不能同时使用")

    async def gen():
        if consult_roles:
            agen = run_consult(db, user, team, body.message, body.session_id, consult_roles)
        else:
            agen = run_chat(db, user, team, body.message, body.session_id, forced)
        async for chunk in agen:
            yield chunk

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
