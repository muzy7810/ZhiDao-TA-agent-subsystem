from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.config import settings
from app.core.rate_limit import login_limiter
from app.core.security import create_access_token, hash_password, verify_password
from app.database import get_db
from app.models import OperationLog, User
from app.schemas.auth import ChangePasswordIn, LoginIn, LoginOut, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])
_DUMMY_HASH = hash_password("unused-auth-timing-placeholder")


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

    db.add(
        OperationLog(
            user_id=user.id,
            action="login",
            target=f"user:{user.id}",
            detail={"username": user.username, "role": user.role},
            ip=request.client.host if request.client else None,
        )
    )
    db.commit()

    return LoginOut(
        access_token=create_access_token(user.id, user.role, user.auth_version),
        must_change_password=user.must_change_password,
        user=UserOut.model_validate(user),
    )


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
