from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database import get_db
from app.models import Team, TeamMember, User

router = APIRouter(prefix="/teams", tags=["teams"])


@router.get("/my")
def my_team(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """学生看本组与成员；助教看所带组；教师看全部组（V0.1 只读）。"""
    if user.role == "student":
        rows = db.query(TeamMember).filter(TeamMember.student_id == user.id).all()
        teams = []
        for row in rows:
            team = db.get(Team, row.team_id)
            teams.append(_team_payload(db, team, is_leader=row.is_leader))
        return {"role": user.role, "teams": teams}

    if user.role == "ta":
        teams = db.query(Team).filter(Team.ta_id == user.id).all()
        return {"role": user.role, "teams": [_team_payload(db, t) for t in teams]}

    if user.role == "teacher":
        teams = db.query(Team).order_by(Team.team_no).all()
        return {"role": user.role, "teams": [_team_payload(db, t) for t in teams]}

    return {"role": "admin", "teams": []}


def _team_payload(db: Session, team: Team, is_leader: bool = False) -> dict:
    members = (
        db.query(TeamMember, User)
        .join(User, User.id == TeamMember.student_id)
        .filter(TeamMember.team_id == team.id)
        .order_by(TeamMember.is_leader.desc(), User.username)
        .all()
    )
    return {
        "id": team.id,
        "team_no": team.team_no,
        "name": team.name,
        "is_leader": is_leader,
        "members": [
            {
                "username": u.username,
                "real_name": u.real_name,
                "is_leader": m.is_leader,
                "skill_tags": m.skill_tags or [],
            }
            for m, u in members
        ],
    }
