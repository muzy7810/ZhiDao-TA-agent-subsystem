from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import case
from sqlalchemy.orm import Session

from app.api.deps import get_teaching_team, require_roles
from app.database import get_db
from app.models import OperationLog, RiskRecord, Team, User
from app.services.risk_engine import scan_risks

router = APIRouter(prefix="/risks", tags=["risks"])
staff = require_roles("teacher", "ta")


def scoped_teams(db, user, team_id=None):
    if team_id is not None:
        return [get_teaching_team(db, user, team_id)]
    query = db.query(Team)
    if user.role == "ta":
        query = query.filter(Team.ta_id == user.id)
    return query.order_by(Team.team_no).all()


@router.post("/scan")
def scan(team_id: int | None = None, user: User = Depends(staff), db: Session = Depends(get_db)):
    return scan_risks(db, scoped_teams(db, user, team_id))


@router.get("")
def list_risks(status: Literal["open", "resolved", "ignored"] | None = None, team_id: int | None = None,
               page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
               user: User = Depends(staff), db: Session = Depends(get_db)):
    teams = {t.id: t for t in scoped_teams(db, user, team_id)}
    query = db.query(RiskRecord).filter(RiskRecord.team_id.in_(teams))
    if status:
        query = query.filter(RiskRecord.status == status)
    total = query.count()
    priority = case((RiskRecord.level == "high", 0), (RiskRecord.level == "medium", 1), else_=2)
    rows = query.order_by(priority, RiskRecord.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {"total": total, "items": [{"id": r.id, "team_id": r.team_id, "team_no": teams[r.team_id].team_no,
        "team_name": teams[r.team_id].name, "risk_type": r.risk_type, "level": r.level, "status": r.status,
        "description": r.description, "suggestion": r.suggestion, "detected_at": r.detected_at.isoformat() + "Z"} for r in rows]}


class RiskHandle(BaseModel):
    status: Literal["resolved", "ignored"]


@router.patch("/{risk_id}")
def handle(risk_id: int, body: RiskHandle, user: User = Depends(staff), db: Session = Depends(get_db)):
    from fastapi import HTTPException

    row = db.query(RiskRecord).filter_by(id=risk_id).with_for_update().first()
    if row is None:
        raise HTTPException(404, "风险记录不存在")
    get_teaching_team(db, user, row.team_id)
    if row.status == body.status:
        return {"id": row.id, "status": row.status}
    if row.status != "open":
        raise HTTPException(409, "该风险已处置，请刷新列表")
    row.status = body.status
    db.add(OperationLog(user_id=user.id, action="risk_handle", target=f"risk:{row.id}",
                        detail={"status": body.status, "team_id": row.team_id}))
    db.commit()
    return {"id": row.id, "status": row.status}
