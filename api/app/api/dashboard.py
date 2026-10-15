"""教师/助教看板：全组进度红黄绿汇总。"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database import get_db
from app.models import ProgressSnapshot, Team, TeamMember, User

dashboard_router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@dashboard_router.get("/teams")
def dashboard_teams(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """组进度汇总：teacher/admin 全量、ta 所带组、student 403。

    health：green ≥60 / yellow 20-59 / red <20 / none 无快照（未绑仓库≠落后）。
    """
    if user.role in ("teacher", "admin"):
        teams = db.query(Team).order_by(Team.team_no).all()
    elif user.role == "ta":
        teams = db.query(Team).filter(Team.ta_id == user.id).order_by(Team.team_no).all()
    else:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "看板面向教师/助教账号")

    items = []
    for t in teams:
        snap = (
            db.query(ProgressSnapshot)
            .filter(ProgressSnapshot.team_id == t.id)
            .order_by(ProgressSnapshot.id.desc())
            .first()
        )
        pct = float(snap.progress_pct) if snap is not None and snap.progress_pct is not None else None
        if pct is None:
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
                "member_count": member_count,
                "stage": snap.stage if snap else None,
                "progress_pct": pct,
                "snapshot_at": snap.snapshot_at.isoformat() if snap else None,
                "health": health,
            }
        )
    return items
