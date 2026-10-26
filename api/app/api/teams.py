import io

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.config import settings
from app.core.security import hash_password
from app.database import get_db
from app.models import OperationLog, Team, TeamMember, User
from app.schemas.plans import SkillTagsIn
from app.services.team_import import MAX_BYTES, REQUIRED_COLUMNS, parse_workbook

router = APIRouter(prefix="/teams", tags=["teams"])

INITIAL_PASSWORD_PREFIX = "Zd@"


class GroupImportError(Exception):
    """单个组的落库失败（整体回滚该组）。"""


@router.get("/import-template")
def download_template(user: User = Depends(require_roles("teacher"))):
    """下载导入模板：表头 + 示例 + 说明 sheet。"""
    wb = Workbook()
    ws = wb.active
    ws.title = "导入模板"
    ws.append(REQUIRED_COLUMNS)
    ws.append(["G01", "智能校园问答助手", "230101", "张三", "是", "ta001"])
    ws.append(["G01", "", "230102", "李四", "否", ""])
    ws.append(["G02", "校园二手交易平台", "230201", "王五", "是", "ta001"])
    info = wb.create_sheet("填写说明")
    info["A1"] = "1. 每行一个成员，同一组成员填写相同的组号/组名/助教工号"
    info["A2"] = "2. 每组必须恰好有一个成员的「是否组长」填「是」"
    info["A3"] = "3. 「是否组长」只接受：是 / 否（留空视为否）"
    info["A4"] = "4. 助教工号必须是系统中已存在的助教或教师账号"
    info["A5"] = ("5. 生产环境请先由管理员创建学生账号，再导入分组；不自动创建可猜测密码的账号"
                  if settings.APP_ENV == "production"
                  else "5. 新学生账号初始密码为 Zd@+学号后6位，首次登录须修改")
    info["A6"] = "6. 组号已存在时将更新该组信息（成员名单以本次上传为准，技能标签保留）"
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="team_import_template.xlsx"'},
    )


@router.post("/import")
def import_teams(
    file: UploadFile,
    request: Request,
    user: User = Depends(require_roles("teacher")),
    db: Session = Depends(get_db),
):
    """Excel 批量建组。组号已存在 = 更新该组（名单以本次为准，保留已有技能标签）。"""
    try:
        data = file.file.read(MAX_BYTES + 1)
    finally:
        file.file.close()
    if not data:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "未收到文件内容")
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "课题组表格不能超过2 MB")
    groups, errors, warnings, skipped_team_nos = parse_workbook(data)
    total_teams = len(groups) + len(set(skipped_team_nos))  # 文件中尝试导入的全部组

    ta_candidates = db.query(User).filter(User.role.in_(["ta", "teacher"]), User.status == "active").all()
    ta_map = {u.username: u for u in ta_candidates}

    created = updated = 0
    for g in groups:
        existed_before = db.query(Team).filter(Team.team_no == g["team_no"]).first() is not None
        try:
            _apply_group(db, g, ta_map, created_by=user.id)
        except GroupImportError as e:
            db.rollback()
            errors.append({"team_no": g["team_no"], "row": g["rows"][0], "reason": str(e)})
            continue
        db.commit()
        if existed_before:
            updated += 1
        else:
            created += 1

    failed = total_teams - created - updated
    db.add(
        OperationLog(
            user_id=user.id,
            action="team_import",
            target=file.filename or "upload.xlsx",
            detail={"created": created, "updated": updated, "failed": failed, "warnings": len(warnings)},
            ip=request.client.host if request.client else None,
        )
    )
    db.commit()
    return {
        "total": total_teams,
        "created": created,
        "updated": updated,
        "failed": failed,
        "errors": errors,
        "warnings": warnings,
    }


def _apply_group(db: Session, g: dict, ta_map: dict, created_by: int) -> None:
    """落库一个组。失败抛 GroupImportError（由调用方回滚）。"""
    ta = ta_map.get(g["ta_username"])
    if ta is None:
        raise GroupImportError(f"助教账号 {g['ta_username']} 不存在（须为系统中已导入的助教/教师工号）")

    member_users = []
    for m in g["members"]:
        u = db.query(User).filter(User.username == m["username"]).first()
        if u is None:
            if settings.APP_ENV == "production":
                raise GroupImportError(f"学号 {m['username']} 尚无账号，请先由管理员创建账号后再导入分组")
            u = User(
                username=m["username"],
                password_hash=hash_password(INITIAL_PASSWORD_PREFIX + m["username"][-6:]),
                real_name=m["real_name"],
                role="student",
                must_change_password=True,
            )
            db.add(u)
            db.flush()
        elif u.role != "student":
            raise GroupImportError(f"学号 {m['username']} 已存在且不是学生账号，无法作为成员导入")
        member_users.append((u, m))

    team = db.query(Team).filter(Team.team_no == g["team_no"]).first()
    if team is None:
        team = Team(team_no=g["team_no"], name=g["name"], ta_id=ta.id, created_by=created_by)
        db.add(team)
        db.flush()
        old_tags: dict[int, list | None] = {}
    else:
        old_tags = {
            tm.student_id: tm.skill_tags
            for tm in db.query(TeamMember).filter(TeamMember.team_id == team.id).all()
        }
        team.name = g["name"]
        team.ta_id = ta.id

    db.query(TeamMember).filter(TeamMember.team_id == team.id).delete()
    for u, m in member_users:
        db.add(
            TeamMember(
                team_id=team.id,
                student_id=u.id,
                is_leader=m["is_leader"],
                skill_tags=old_tags.get(u.id),
            )
        )


@router.get("")
def list_teams(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """组列表：教师看全部，助教看所带组，其他角色403。"""
    if user.role == "teacher":
        teams = db.query(Team).order_by(Team.team_no).all()
    elif user.role == "ta":
        teams = db.query(Team).filter(Team.ta_id == user.id).order_by(Team.team_no).all()
    else:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "学生请使用 /teams/my 查看本组")
    return [_team_payload(db, t) for t in teams]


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


@router.patch("/my/skills")
def update_my_skills(
    body: SkillTagsIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """学生更新本人技能标签。"""
    if user.role != "student":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "技能标签面向学生账号")
    row = (
        db.query(TeamMember)
        .filter(TeamMember.student_id == user.id)
        .order_by(TeamMember.id.asc())
        .first()
    )
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "尚未归属任何课题组")
    row.skill_tags = body.skill_tags
    db.commit()
    return {"skill_tags": body.skill_tags}


def _team_payload(db: Session, team: Team, is_leader: bool = False) -> dict:
    members = (
        db.query(TeamMember, User)
        .join(User, User.id == TeamMember.student_id)
        .filter(TeamMember.team_id == team.id)
        .order_by(TeamMember.is_leader.desc(), User.username)
        .all()
    )
    ta_name = None
    if team.ta_id:
        ta = db.get(User, team.ta_id)
        ta_name = ta.real_name or ta.username if ta else None
    return {
        "id": team.id,
        "team_no": team.team_no,
        "name": team.name,
        "ta_name": ta_name,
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
