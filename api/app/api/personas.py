from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database import get_db
from app.models import AgentPersona, User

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
