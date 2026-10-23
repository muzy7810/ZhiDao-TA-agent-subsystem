"""JWT 认证与 RBAC 依赖注入。"""
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decode_token
from app.database import get_db
from app.models import Team, TeamMember, User

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "未登录或凭证缺失")
    payload = decode_token(credentials.credentials)
    if payload is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "登录已过期，请重新登录")
    user = db.get(User, int(payload["sub"]))
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "账号不存在")
    if user.status != "active":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "账号已被停用")
    if payload.get("ver", 0) != user.auth_version:
        raise HTTPException(401, "账号凭证已更新，请重新登录")
    if user.must_change_password and request.url.path != "/api/v1/auth/change-password":
        raise HTTPException(403, "请先修改初始或重置密码")
    return user


def require_roles(*roles: str):
    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "无权限执行该操作")
        return user

    return checker


def get_student_team(db: Session, user: User) -> Team:
    """学生 → 本组（会话归属上下文）。V0.1 会话相关接口仅面向学生。"""
    if user.role != "student":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "V0.1 阶段会话功能面向学生账号开放")
    row = (
        db.query(TeamMember)
        .filter(TeamMember.student_id == user.id)
        .order_by(TeamMember.id.asc())
        .first()
    )
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "尚未归属任何课题组，请联系教师/助教建组")
    team = db.get(Team, row.team_id)
    if team is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "课题组不存在")
    return team


def get_teaching_team(db: Session, user: User, team_id: int) -> Team:
    """教学只读资源：教师全量，助教只看所带组；其他角色403，跨组404。"""
    if user.role not in {"teacher", "ta"}:
        raise HTTPException(403, "教学资料仅面向教师与所带组助教")
    query = db.query(Team).filter(Team.id == team_id)
    if user.role == "ta":
        query = query.filter(Team.ta_id == user.id)
    team = query.first()
    if team is None:
        raise HTTPException(404, "课题组不存在")
    return team
