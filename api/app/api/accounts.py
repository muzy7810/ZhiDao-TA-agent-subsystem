"""Admin account lifecycle. Preserve referenced users and audit every change."""

import io
import zipfile

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from openpyxl import Workbook, load_workbook
from pydantic import ValidationError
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


@router.get("/users/import-template")
def account_template(actor: User = Depends(admin_only)):
    book = Workbook()
    sheet = book.active
    sheet.append(["账号", "姓名", "角色", "初始密码"])
    notes = book.create_sheet("说明")
    notes.append(["角色填写 student / ta / teacher / admin；密码8至128字符；账号按文本填写。"])
    notes.append(["仅新建账号，不调整课题组。最多500行，任一行错误则整批不保存。首次登录须改密。"])
    stream = io.BytesIO()
    book.save(stream)
    stream.seek(0)
    return StreamingResponse(stream, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": 'attachment; filename="accounts.xlsx"'})


@router.post("/users/import")
def import_accounts(file: UploadFile, actor: User = Depends(admin_only), db: Session = Depends(get_db)):
    """独立账号批量导入：整批校验后原子新建，不改组、角色或既有密码。"""
    try:
        raw = file.file.read(2 * 1024 * 1024 + 1)
        if not raw or len(raw) > 2 * 1024 * 1024 or not (file.filename or "").lower().endswith(".xlsx"):
            raise HTTPException(400, "请选择不超过2MB的.xlsx账号表格")
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            if len(archive.infolist()) > 2000 or sum(e.file_size for e in archive.infolist()) > 20 * 1024 * 1024:
                raise HTTPException(400, "表格展开内容过大，请拆分导入")
        book = load_workbook(io.BytesIO(raw), read_only=True, data_only=False)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(400, "表格损坏或格式不支持，请重新下载模板") from None
    finally:
        file.file.close()
    parsed, seen, errors = [], set(), []
    try:
        rows = book.active.iter_rows(values_only=True)
        if tuple(next(rows, ())) != ("账号", "姓名", "角色", "初始密码"):
            raise HTTPException(400, "表头需依次为：账号、姓名、角色、初始密码")
        for number, values in enumerate(rows, 2):
            if number > 501:
                raise HTTPException(400, "一次最多导入500行")
            if not any(v is not None for v in values):
                continue
            try:
                if len(values) != 4 or not all(isinstance(v, str) and not v.startswith("=") for v in values):
                    raise ValueError()
                body = AccountCreate(username=values[0], real_name=values[1], role=values[2].strip(), password=values[3])
                if body.username in seen or db.query(User.id).filter_by(username=body.username).first():
                    errors.append(f"第{number}行账号重复或已存在")
                seen.add(body.username)
                parsed.append(body)
            except (ValueError, ValidationError):
                errors.append(f"第{number}行无效：按文本填写账号、姓名、角色及8至128字符初始密码")
        if errors or not parsed:
            raise HTTPException(400, "；".join(errors[:20]) if errors else "表格没有账号数据")
        for body in parsed:
            db.add(User(username=body.username, real_name=body.real_name, role=body.role,
                        password_hash=hash_password(body.password), must_change_password=True))
        db.add(OperationLog(user_id=actor.id, action="account_import", target="users", detail={"created": len(parsed)}))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "账号已被其他操作创建，请刷新后重试") from None
    finally:
        book.close()
    return {"created": len(parsed)}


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
    page: int = Query(1, ge=1), action: str = "", user_id: int | None = None,
    actor: User = Depends(admin_only), db: Session = Depends(get_db)
):
    rows = db.query(OperationLog)
    if action:
        rows = rows.filter(OperationLog.action.contains(action, autoescape=True))
    if user_id is not None:
        rows = rows.filter(OperationLog.user_id == user_id)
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
