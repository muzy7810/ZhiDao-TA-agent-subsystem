import logging
from contextlib import aclosing
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_student_team
from app.database import get_db
from app.models import AgentPersona, ChatSession, ChatTurnReceipt, User
from app.schemas.chat import ChatIn
from app.services.agent_runtime import (
    FRIENDLY_LLM_ERROR,
    ChatRejected,
    run_chat,
    run_consult,
    sse_event,
)
from app.services.chat_receipts import TurnKey, claim_turn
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


def _replay(db, key):
    saved = key.receipt(db) if key else None
    if saved is None:
        return None
    if saved.fingerprint != key.fingerprint:
        raise ChatRejected("这次发送的内容已变更，请作为新问题发送")
    return sse_event("done", {"session_id": saved.session_id, "replayed": True})


@router.get("/chat/receipts/{request_key}")
def chat_receipt(request_key: UUID, response: Response, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    team = get_student_team(db, user)
    saved = db.get(ChatTurnReceipt, (user.id, team.id, str(request_key)))
    if saved is None:
        raise HTTPException(404, "暂未找到已保存的回复", headers={"Cache-Control": "no-store"})
    response.headers["Cache-Control"] = "no-store"
    return {"session_id": saved.session_id}


@router.post("/chat")
def chat(
    body: ChatIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """对话：自动路由 / 定向咨询（role_code）/ 多角色会诊（consult_roles ≥2），SSE 流式返回。"""
    team = get_student_team(db, user)
    key = TurnKey.from_body(user.id, team.id, body)
    try:
        replay = _replay(db, key)
    except ChatRejected as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    consult_roles = _validate_consult_roles(db, body.consult_roles) if not replay else []
    forced = _validate_role(db, body.role_code) if not replay else None
    if forced and consult_roles:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "定向咨询与会诊不能同时使用")

    async def gen():
        try:
            if replay:
                yield replay
                return
            with claim_turn(key) as claimed:
                existing = _replay(db, key)
                if existing:
                    yield existing
                    return
                if not claimed:
                    yield sse_event("error", {"message": "这次提问仍在处理，请稍后恢复或重试。"})
                    return
                events = (run_consult(db, user, team, body.message, body.session_id, consult_roles, key)
                          if consult_roles else run_chat(db, user, team, body.message, body.session_id, forced, key))
                async with aclosing(events) as stream:
                    async for event in stream:
                        yield event
        except ChatRejected as exc:
            db.rollback()
            yield sse_event("error", {"message": str(exc)})
        except IntegrityError:
            # Another worker may have committed this key first. Roll back all of this worker's rows.
            db.rollback()
            try:
                existing = _replay(db, key)
            except ChatRejected as exc:
                yield sse_event("error", {"message": str(exc)})
                return
            yield existing or sse_event("error", {"message": FRIENDLY_LLM_ERROR})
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
