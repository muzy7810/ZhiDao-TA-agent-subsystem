import logging

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.config import settings
from app.database import get_db
from app.models import AgentPersona, AgentPersonaHistory, User
from app.schemas.personas import PersonaPutIn, PersonaTestIn
from app.services.llm_gateway import LLMError, chat_once

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/personas", tags=["personas"])


class PersonaOut(BaseModel):
    role_code: str
    role_name: str
    description: str

    model_config = {"from_attributes": True}


@router.get("")
def list_personas(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """9 张人设卡公开信息（不含 system_prompt，V0.3 开放助教编辑）。"""
    rows = (
        db.query(AgentPersona)
        .filter(AgentPersona.status == "enabled")
        .order_by(AgentPersona.id.asc())
        .all()
    )
    return [PersonaOut.model_validate(p).model_dump() for p in rows]


# ---------------------------------------------------------------- 人设卡管理（助教端差异化核心）


def _persona_or_404(db: Session, role_code: str) -> AgentPersona:
    persona = db.query(AgentPersona).filter(AgentPersona.role_code == role_code).first()
    if persona is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "人设卡不存在")
    return persona


def _history_out(h: AgentPersonaHistory) -> dict:
    return {
        "version": h.version,
        "role_name": h.role_name,
        "description": h.description,
        "system_prompt": h.system_prompt,
        "updated_by": h.updated_by,
        "created_at": h.created_at.isoformat(),
    }


def _manage_out(db: Session, p: AgentPersona) -> dict:
    history = (
        db.query(AgentPersonaHistory)
        .filter(AgentPersonaHistory.persona_id == p.id)
        .order_by(AgentPersonaHistory.version.desc())
        .all()
    )
    return {
        "id": p.id,
        "role_code": p.role_code,
        "role_name": p.role_name,
        "description": p.description,
        "system_prompt": p.system_prompt,
        "tools": p.tools or [],
        "version": p.version,
        "status": p.status,
        "updated_at": p.updated_at.isoformat(),
        "history": [_history_out(h) for h in history],
    }


@router.get("/manage")
def list_personas_manage(
    user: User = Depends(require_roles("ta", "teacher")),
    db: Session = Depends(get_db),
):
    """人设卡管理列表：含 system_prompt、版本号与版本历史（助教端差异化核心）。"""
    rows = db.query(AgentPersona).order_by(AgentPersona.id.asc()).all()
    return [_manage_out(db, p) for p in rows]


@router.put("/manage/{role_code}")
def update_persona(
    role_code: str,
    body: PersonaPutIn,
    user: User = Depends(require_roles("ta", "teacher")),
    db: Session = Depends(get_db),
):
    """保存人设卡产生新版本：补记旧版本快照（缺失时）→ 主表更新 → 记录新版本。"""
    persona = _persona_or_404(db, role_code)
    has_current_snapshot = (
        db.query(AgentPersonaHistory)
        .filter(
            AgentPersonaHistory.persona_id == persona.id,
            AgentPersonaHistory.version == persona.version,
        )
        .first()
        is not None
    )
    if not has_current_snapshot:  # 首次编辑：先把当前版本（如种子 v1）补入历史，保证链完整
        db.add(
            AgentPersonaHistory(
                persona_id=persona.id,
                version=persona.version,
                role_name=persona.role_name,
                description=persona.description,
                system_prompt=persona.system_prompt,
                tools=persona.tools,
                updated_by=persona.updated_by,
            )
        )
    persona.version += 1
    persona.role_name = body.role_name or persona.role_name
    persona.description = body.description if body.description is not None else persona.description
    persona.system_prompt = body.system_prompt
    persona.status = body.status or persona.status
    persona.updated_by = user.id
    db.add(
        AgentPersonaHistory(
            persona_id=persona.id,
            version=persona.version,
            role_name=persona.role_name,
            description=persona.description,
            system_prompt=persona.system_prompt,
            tools=persona.tools,
            updated_by=user.id,
        )
    )
    db.commit()
    db.refresh(persona)
    return _manage_out(db, persona)


@router.post("/manage/{role_code}/test")
async def test_persona(
    role_code: str,
    body: PersonaTestIn,
    user: User = Depends(require_roles("ta", "teacher")),
    db: Session = Depends(get_db),
):
    """试问调试：选定角色 + 测试问题即时返回回答；不落库（可传草稿 prompt 即时验证）。"""
    persona = _persona_or_404(db, role_code)
    system_prompt = body.system_prompt or persona.system_prompt
    try:
        answer, usage = await chat_once(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": body.question},
            ],
            temperature=settings.LLM_TEMPERATURE,
            max_tokens=settings.LLM_MAX_TOKENS,
        )
    except LLMError as e:
        logger.error("人设卡试问失败 role=%s: %s", role_code, e)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "AI 服务暂时不可用，请稍后重试；若持续失败请联系助教")
    return {"answer": answer, "usage": usage, "version": persona.version}
