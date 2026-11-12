import logging
from contextlib import aclosing

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_student_team
from app.database import get_db
from app.models import AgentPersona, ChatSession, User
from app.schemas.chat import ChatIn
from app.services.agent_runtime import (
    FRIENDLY_LLM_ERROR,
    ChatRejected,
    run_chat,
    run_consult,
    sse_event,
)
from app.services.dispatch import assess
from app.services.faq_matcher import match_confirmed
from app.services.llm_gateway import LLMError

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
        try:
            events = (run_consult(db, user, team, body.message, body.session_id, consult_roles)
                      if consult_roles else run_chat(db, user, team, body.message, body.session_id, forced))
            async with aclosing(events) as stream:
                async for event in stream:
                    yield event
        except ChatRejected as exc:
            db.rollback()
            yield sse_event("error", {"message": str(exc)})
        except (LLMError, SQLAlchemyError) as exc:
            db.rollback()
            logging.getLogger(__name__).warning("对话未完成：%s", type(exc).__name__)
            yield sse_event("error", {"message": FRIENDLY_LLM_ERROR})

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/dispatch")
async def dispatch(
    body: ChatIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    team = get_student_team(db, user)
    if body.consult_roles and body.role_code and body.role_code != "dispatcher":
        raise HTTPException(400, "定向咨询与会诊不能同时使用")
    last_role = None
    if body.session_id is not None:
        session = db.get(ChatSession, body.session_id)
        if not session or session.team_id != team.id or session.status == "archived":
            raise HTTPException(404, "会话不存在或已归档")
        last_role = session.last_role
    enabled = {
        p.role_code
        for p in db.query(AgentPersona).filter_by(status="enabled")
        if p.role_code != "dispatcher"
    }
    selected = _validate_consult_roles(db, body.consult_roles) or (
        [_validate_role(db, body.role_code)]
        if body.role_code and body.role_code != "dispatcher"
        else []
    )
    if not body.consult_roles and match_confirmed(db, body.message) is not None:
        return {
            "roles": selected,
            "mismatch": False,
            "reason": "已匹配常见问题，将直接返回标准答案",
        }
    return await assess(body.message, selected, enabled, last_role)
