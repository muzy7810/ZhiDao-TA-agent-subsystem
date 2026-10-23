"""Admin account lifecycle. Preserve referenced users and audit every change."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.security import hash_password
from app.database import get_db
from app.models import OperationLog, Team, TeamMember, User
from app.schemas.accounts import AccountCreate, AccountPatch, PasswordReset

router = APIRouter(prefix="/admin", tags=["accounts"])
admin_only = require_roles("admin")


def out(u):
    return {
        k: getattr(u, k)
        for k in ("id", "username", "real_name", "role", "status", "must_change_password")
    }


def log(db, actor, action, target, detail=None):
    db.add(OperationLog(user_id=actor.id, action=action, target=f"user:{target.id}", detail=detail))


@router.get("/users")
def users(
    q: str = "",
    role: str = "",
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    actor: User = Depends(admin_only),
    db: Session = Depends(get_db),
):
    rows = db.query(User)
    if q:
        rows = rows.filter(
            or_(
                User.username.contains(q, autoescape=True),
                User.real_name.contains(q, autoescape=True),
            )
        )
    if role:
        rows = rows.filter(User.role == role)
    return {
        "total": rows.count(),
        "items": [out(u) for u in rows.order_by(User.id).offset((page - 1) * size).limit(size)],
    }


@router.post("/users")
def create(body: AccountCreate, actor: User = Depends(admin_only), db: Session = Depends(get_db)):
    u = User(
        username=body.username,
        real_name=body.real_name,
        role=body.role,
        password_hash=hash_password(body.password),
        must_change_password=True,
    )
    db.add(u)
    try:
        db.flush()
        log(db, actor, "account_create", u, {"role": u.role})
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "用户名已存在") from None
    return out(u)


def target(db, user_id):
    u = db.query(User).filter_by(id=user_id).with_for_update().first()
    if u is None:
        raise HTTPException(404, "账号不存在")
    return u


@router.patch("/users/{user_id}")
def patch(
    user_id: int,
    body: AccountPatch,
    actor: User = Depends(admin_only),
    db: Session = Depends(get_db),
):
    # Serialise admin lifecycle changes, including the last-admin invariant.
    list(db.query(User).filter(User.role == "admin").order_by(User.id).with_for_update())
    u = target(db, user_id)
    changes = body.model_dump(exclude_unset=True)
    if any(v is None for v in changes.values()):
        raise HTTPException(400, "账号字段不能清空")
    demoting = changes.get("role", u.role) != "admin" or changes.get("status", u.status) != "active"
    if u.id == actor.id and demoting:
        raise HTTPException(400, "不能停用自己或降低自己的管理员权限")
    if u.role == "admin" and u.status == "active" and demoting:
        if db.query(User).filter(User.role == "admin", User.status == "active").count() <= 1:
            raise HTTPException(400, "必须保留至少一个有效管理员")
    if body.role and body.role != u.role:
        if (
            db.query(TeamMember).filter_by(student_id=u.id).first()
            or db.query(Team).filter_by(ta_id=u.id).first()
        ):
            raise HTTPException(400, "账号仍有课题组关联，请先调整组内分工后再变更角色")
    if any(k in changes and changes[k] != getattr(u, k) for k in ("role", "status")):
        u.auth_version = User.auth_version + 1
    for k, v in changes.items():
        setattr(u, k, v)
    log(db, actor, "account_update", u, changes)
    db.commit()
    return out(u)


@router.post("/users/{user_id}/reset-password")
def reset(
    user_id: int,
    body: PasswordReset,
    actor: User = Depends(admin_only),
    db: Session = Depends(get_db),
):
    u = target(db, user_id)
    if u.id == actor.id:
        raise HTTPException(400, "请通过个人修改密码流程修改自己的密码")
    u.password_hash = hash_password(body.password)
    u.must_change_password = True
    u.auth_version = User.auth_version + 1
    log(db, actor, "account_reset_password", u)
    db.commit()
    return {"ok": True}


@router.get("/logs")
def logs(
    page: int = Query(1, ge=1), actor: User = Depends(admin_only), db: Session = Depends(get_db)
):
    rows = db.query(OperationLog)
    return {
        "total": rows.count(),
        "items": [
            {
                "id": r.id,
                "user_id": r.user_id,
                "action": r.action,
                "target": r.target,
                "detail": r.detail,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows.order_by(OperationLog.id.desc()).offset((page - 1) * 20).limit(20)
        ],
    }
