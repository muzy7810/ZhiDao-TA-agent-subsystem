import ipaddress

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.config import settings
from app.core.rate_limit import login_limiter
from app.core.security import create_access_token, hash_password, verify_password
from app.database import get_db
from app.models import OperationLog, TeamMember, User
from app.schemas.auth import (
    AccountAccessOut,
    ChangePasswordIn,
    DemoLoginIn,
    DemoRoleOut,
    EntryOptionsOut,
    LoginIn,
    LoginOut,
    UserOut,
)

router = APIRouter(prefix="/auth", tags=["auth"])
_DUMMY_HASH = hash_password("unused-auth-timing-placeholder")

_DEMO_ROLES = {
    "admin": {
        "label": "管理员",
        "username": "admin",
        "role": "admin",
        "write_scope": "账号生命周期、审计与用量",
        "recommendation": "可修改隔离副本，建议最后体验",
    },
    "teacher": {
        "label": "教师",
        "username": "teacher001",
        "role": "teacher",
        "write_scope": "班级编组、提醒与教学跟进",
        "recommendation": "可修改隔离副本",
    },
    "ta": {
        "label": "助教",
        "username": "ta001",
        "role": "ta",
        "write_scope": "所带组、FAQ 审核与人设版本",
        "recommendation": "可修改隔离副本",
    },
    "student_leader": {
        "label": "学生组长",
        "username": "stu201",
        "role": "student",
        "write_scope": "G02 任务书、规划、源码与组内事项",
        "recommendation": "可修改隔离副本",
    },
    "student_member": {
        "label": "学生组员",
        "username": "stu202",
        "role": "student",
        "write_scope": "G02 个人任务、申请与本组资料",
        "recommendation": "权限最小，建议作为浏览起点",
    },
}


def _demo_enabled() -> bool:
    return settings.DEMO_LOGIN_ENABLED and settings.APP_ENV == "test"


def _is_loopback(request: Request) -> bool:
    host = request.client.host if request.client else ""
    if host in {"testclient", "localhost"}:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _account_request_url() -> str | None:
    value = settings.ACCOUNT_REQUEST_URL
    if not value:
        return None
    if not value.lower().startswith(("https://", "http://", "mailto:")):
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "账号申请入口配置无效")
    return value


def _issue_login(user: User, request: Request, db: Session, action: str, detail: dict | None = None) -> LoginOut:
    db.add(
        OperationLog(
            user_id=user.id,
            action=action,
            target=f"user:{user.id}",
            detail={"username": user.username, "role": user.role, **(detail or {})},
            ip=request.client.host if request.client else None,
        )
    )
    db.commit()
    return LoginOut(
        access_token=create_access_token(user.id, user.role, user.auth_version),
        must_change_password=user.must_change_password,
        user=UserOut.model_validate(user),
    )


@router.get("/entry-options", response_model=EntryOptionsOut)
def entry_options():
    demo = _demo_enabled()
    return EntryOptionsOut(
        demo_login_enabled=demo,
        demo_roles=[
            DemoRoleOut(key=key, **value)
            for key, value in _DEMO_ROLES.items()
        ] if demo else [],
        account_access=AccountAccessOut(
            title="账号由课程管理员统一开通",
            summary=(
                "智导不开放匿名注册。请通过课程群联系任课教师或课程管理员，"
                "提供学号/工号、姓名和课程信息；收到初始密码后登录，并按提示设置自己的密码。"
            ),
            request_url=_account_request_url(),
        ),
    )


@router.post("/demo-login", response_model=LoginOut)
def demo_login(body: DemoLoginIn, request: Request, db: Session = Depends(get_db)):
    if not _demo_enabled():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "内测入口未开放")
    if not _is_loopback(request):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "隔离内测仅允许本机访问")
    source = request.client.host if request.client else "unknown"
    login_limiter.check(source, f"demo:{body.role_key}")
    spec = _DEMO_ROLES[body.role_key]
    user = db.query(User).filter(User.username == spec["username"]).first()
    if user is None or user.status != "active" or user.role != spec["role"]:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "隔离演示账号未准备完成，请重新启动本地演示",
        )
    if user.role == "student":
        membership = (
            db.query(TeamMember)
            .filter(TeamMember.student_id == user.id)
            .order_by(TeamMember.id.asc())
            .first()
        )
        expected_leader = body.role_key == "student_leader"
        if membership is None or membership.is_leader is not expected_leader:
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "隔离演示学生分组与角色不一致，请重新准备演示数据",
            )
    return _issue_login(
        user,
        request,
        db,
        "demo_login",
        {"mode": "isolated_demo", "role_key": body.role_key},
    )


@router.post("/login", response_model=LoginOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    if settings.APP_ENV == "production":
        login_limiter.check(request.client.host if request.client else "unknown", body.username)
    user = db.query(User).filter(User.username == body.username).first()
    valid = verify_password(body.password, user.password_hash if user else _DUMMY_HASH)
    if user is None or not valid:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "用户名或密码错误")
    if user.status != "active":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "账号已被停用，请联系管理员")

    return _issue_login(user, request, db, "login")


@router.post("/change-password")
def change_password(
    body: ChangePasswordIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Recheck under lock: concurrent resets/changes must not overwrite each other.
    user = db.query(User).filter_by(id=user.id).populate_existing().with_for_update().one()
    if not verify_password(body.old_password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "原密码不正确")
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    user.auth_version += 1
    db.add(
        OperationLog(
            user_id=user.id,
            action="password_change",
            target=f"user:{user.id}",
            ip=request.client.host if request.client else None,
        )
    )
    db.commit()
    return {"ok": True, "access_token": create_access_token(user.id, user.role, user.auth_version),
            "token_type": "bearer", "must_change_password": False}
