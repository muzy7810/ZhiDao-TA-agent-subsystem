"""教师/助教看板：全组进度红黄绿汇总。"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import case, func
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_teaching_team
from app.database import get_db
from app.models import ProgressSnapshot, RiskRecord, Team, TeamMember, User

dashboard_router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@dashboard_router.get("/teams")
def dashboard_teams(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """组进度汇总：teacher 全量、ta 所带组，其他角色403。

    health：green ≥60 / yellow 20-59 / red <20 / review 待核对（含规则降级）/ none 无快照。
    """
    if user.role == "teacher":
        teams = db.query(Team).order_by(Team.team_no).all()
    elif user.role == "ta":
        teams = db.query(Team).filter(Team.ta_id == user.id).order_by(Team.team_no).all()
    else:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "看板面向教师/助教账号")

    team_ids = [team.id for team in teams]
    risk_counts = {
        tid: (total, high) for tid, total, high in db.query(
            RiskRecord.team_id, func.count(RiskRecord.id),
            func.count(case((RiskRecord.level == "high", 1))),
        ).filter(RiskRecord.team_id.in_(team_ids), RiskRecord.status == "open")
        .group_by(RiskRecord.team_id)
    }

    items = []
    for t in teams:
        snap = (
            db.query(ProgressSnapshot)
            .filter(ProgressSnapshot.team_id == t.id)
            .order_by(ProgressSnapshot.id.desc())
            .first()
        )
        pct = float(snap.progress_pct) if snap is not None and snap.progress_pct is not None else None
        metrics = (snap.metrics or {}) if snap is not None else {}
        if metrics.get("evidence_alignment") == "mismatch" or metrics.get("assessment_mode") == "rule_fallback":
            health = "review"
            pct = None
        elif pct is None:
            health = "none"
        elif pct >= 60:
            health = "green"
        elif pct >= 20:
            health = "yellow"
        else:
            health = "red"
        member_count = db.query(TeamMember).filter(TeamMember.team_id == t.id).count()
        items.append(
            {
                "id": t.id,
                "team_no": t.team_no,
                "name": t.name,
                "ta_name": db.get(User, t.ta_id).real_name if t.ta_id and db.get(User, t.ta_id) else None,
                "member_count": member_count,
                "stage": snap.stage if snap else None,
                "progress_pct": pct,
                "snapshot_at": snap.snapshot_at.isoformat() + "Z" if snap else None,
                "health": health,
                "open_risk_count": risk_counts.get(t.id, (0, 0))[0],
                "high_risk_count": risk_counts.get(t.id, (0, 0))[1],
            }
        )
    return items


@dashboard_router.get("/teams/{team_id}")
def teaching_detail(team_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """只读教学过程资料，不查询或返回会话正文与源码归档存储位置。"""
    from app.api.plans import _current_plan, _plan_out, _taskbook_out
    from app.api.progress import _snapshot_out
    from app.models import PlanTask, TaskBook

    team = get_teaching_team(db, user, team_id)
    books = db.query(TaskBook).filter_by(team_id=team.id).order_by(TaskBook.version.desc()).all()
    plan = _current_plan(db, team.id)
    tasks = db.query(PlanTask).filter_by(plan_id=plan.id).order_by(PlanTask.sort_order, PlanTask.id).all() if plan else []
    history = db.query(ProgressSnapshot).filter_by(team_id=team.id).order_by(ProgressSnapshot.id.desc()).limit(30).all()
    return {"team_no": team.team_no, "name": team.name, "taskbooks": [_taskbook_out(b) for b in books],
            "plan": _plan_out(plan, tasks) if plan else None, "history": [_snapshot_out(s) for s in history]}
