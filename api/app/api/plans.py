"""任务书版本、研究规划与看板任务接口。"""
import datetime
import hashlib
import json
import logging
import math

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile, status
from pydantic import ValidationError
from sqlalchemy import func, update
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_student_team, get_teaching_team
from app.database import get_db
from app.models import PlanTask, ResearchPlan, TaskBook, Team, TeamMember, User
from app.schemas.plans import PlanGenerateIn, PlanTaskIn, PlanTaskPatch, TaskBookIn
from app.schemas.progress import ScheduleIn
from app.services import plan_generator
from app.services.llm_gateway import LLMError
from app.services.taskbook_files import MAX_BYTES, extract_taskbook

logger = logging.getLogger(__name__)

taskbooks_router = APIRouter(prefix="/taskbooks", tags=["taskbooks"])
plan_router = APIRouter(prefix="/plan", tags=["plan"])


def _member(db: Session, user: User) -> TeamMember:
    row = (
        db.query(TeamMember)
        .filter(TeamMember.student_id == user.id)
        .order_by(TeamMember.id.asc())
        .first()
    )
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "尚未归属任何课题组")
    return row


def _leader_only(db: Session, user: User) -> TeamMember:
    member = _member(db, user)
    if not member.is_leader:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "仅组长可执行该操作")
    return member


def _taskbook_out(tb: TaskBook) -> dict:
    return {
        "id": tb.id,
        "title": tb.title,
        "content": tb.content,
        "version": tb.version,
        "source_metadata": tb.source_metadata,
        "created_at": tb.created_at.isoformat(),
    }


def _task_fields(t: PlanTask) -> dict:
    return {
        "id": t.id,
        "milestone": t.milestone,
        "title": t.title,
        "description": t.description,
        "role_tag": t.role_tag,
        "status": t.status,
        "due_date": t.due_date.isoformat() if t.due_date else None,
        "sort_order": t.sort_order,
    }


def _task_revision(task: PlanTask) -> str:
    data = json.dumps(_task_fields(task), ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(data.encode()).hexdigest()


def _task_out(t: PlanTask) -> dict:
    return {**_task_fields(t), "revision": _task_revision(t)}


def _require_task_revision(t: PlanTask, revision: str | None) -> None:
    if revision is not None and revision != _task_revision(t):
        raise HTTPException(409, "任务已被其他成员更新。请读取最新内容并核对后再操作。")


def _plan_out(plan: ResearchPlan, tasks: list[PlanTask]) -> dict:
    return {
        "id": plan.id,
        "version": plan.version,
        "task_book_id": plan.task_book_id,
        "generation_note": (plan.content or {}).get("generation_note", ""),
        "generated_by": plan.generated_by,
        "created_at": plan.created_at.isoformat(),
        "tasks": [_task_out(t) for t in tasks],
    }


def _current_plan(db: Session, team_id: int) -> ResearchPlan | None:
    return (
        db.query(ResearchPlan)
        .filter(ResearchPlan.team_id == team_id)
        .order_by(ResearchPlan.version.desc())
        .first()
    )


# ---------------------------------------------------------------- 任务书


@taskbooks_router.post("")
def create_task_book(
    body: TaskBookIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """组长录入/重新录入任务书（新版本纯新增行，旧版本保留）。"""
    team = get_student_team(db, user)
    _leader_only(db, user)
    _lock_plan_team(db, team.id)
    if body.start_date is not None or body.total_days is not None:
        try:
            schedule = ScheduleIn(start_date=body.start_date, total_days=body.total_days)
        except ValidationError:
            raise HTTPException(400, "请同时填写有效开始日期和1至3650的整数总天数")
        team.project_start_date, team.project_total_days = schedule.start_date, schedule.total_days
    last = db.query(func.max(TaskBook.version)).filter(TaskBook.team_id == team.id).scalar() or 0
    tb = TaskBook(team_id=team.id, title=body.title, content=body.content, version=last + 1)
    db.add(tb)
    db.commit()
    db.refresh(tb)
    return _taskbook_out(tb)


@taskbooks_router.post("/upload")
def upload_taskbook(
    file: UploadFile = File(...),
    title: str = Form(...),
    start_date: str = Form(...),
    total_days: str = Form(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """创建项目基线：同一事务保存项目书新版本和工期，仅组长可写。"""
    team = get_student_team(db, user)
    _leader_only(db, user)
    try:
        if not title.strip() or len(title.strip()) > 200:
            raise ValueError("项目名称需为1至200字")
        if not total_days.isdigit():
            raise ValueError("总天数必须是1至3650的整数")
        schedule = ScheduleIn(start_date=start_date, total_days=int(total_days))
        text, metadata = extract_taskbook(file.filename, file.file.read(MAX_BYTES + 1))
    except ValidationError:
        raise HTTPException(400, "工期无效：请填写2000至2090年的开始日期和1至3650天")
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    finally:
        file.file.close()
    _lock_plan_team(db, team.id)
    last = db.query(func.max(TaskBook.version)).filter(TaskBook.team_id == team.id).scalar() or 0
    tb = TaskBook(team_id=team.id, title=title.strip(), content=text, version=last + 1,
                  source_metadata=metadata)
    team.project_start_date, team.project_total_days = schedule.start_date, schedule.total_days
    db.add(tb)
    db.commit()
    db.refresh(tb)
    return _taskbook_out(tb)


@taskbooks_router.get("")
def list_task_books(
    team_id: int | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """学生：本组任务书全部版本（组员可回看）；教师/管理员：?team_id= 指定组只读查看。"""
    if user.role in ("teacher", "ta"):
        if team_id is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "请先选择课题组（?team_id=）")
        team = get_teaching_team(db, user, team_id)
        rows = (
            db.query(TaskBook)
            .filter(TaskBook.team_id == team.id)
            .order_by(TaskBook.version.desc())
            .all()
        )
        return {"team_no": team.team_no, "name": team.name, "is_leader": False, "items": [_taskbook_out(tb) for tb in rows]}
    if user.role == "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "管理员不访问教学资料")

    team = get_student_team(db, user)
    member = _member(db, user)
    rows = (
        db.query(TaskBook)
        .filter(TaskBook.team_id == team.id)
        .order_by(TaskBook.version.desc())
        .all()
    )
    return {"is_leader": member.is_leader, "items": [_taskbook_out(tb) for tb in rows]}


# ---------------------------------------------------------------- 研究规划


@plan_router.get("")
def get_plan(
    version: int | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """当前规划（默认最新版，可 ?version= 回看）+ 版本列表。"""
    team = get_student_team(db, user)
    plans = (
        db.query(ResearchPlan)
        .filter(ResearchPlan.team_id == team.id)
        .order_by(ResearchPlan.version.asc())
        .all()
    )
    if not plans:
        return {"current": None, "versions": []}
    current = plans[-1]
    if version is not None:
        found = next((p for p in plans if p.version == version), None)
        if found is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"规划版本 v{version} 不存在")
        current = found
    tasks = (
        db.query(PlanTask)
        .filter(PlanTask.plan_id == current.id)
        .order_by(PlanTask.milestone.asc(), PlanTask.sort_order.asc(), PlanTask.id.asc())
        .all()
    )
    return {
        "current": _plan_out(current, tasks),
        "versions": [
            {"id": p.id, "version": p.version, "generated_by": p.generated_by, "created_at": p.created_at.isoformat()}
            for p in plans
        ],
    }


@plan_router.post("/generate")
async def generate_plan(
    body: PlanGenerateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """组长基于任务书 AI 生成研究规划（新版本）。"""
    team = get_student_team(db, user)
    _leader_only(db, user)
    tb = db.get(TaskBook, body.task_book_id)
    if tb is None or tb.team_id != team.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "任务书不存在")

    _require_latest_taskbook(db, team.id, tb.id)
    rows = (
        db.query(TeamMember, User)
        .join(User, User.id == TeamMember.student_id)
        .filter(TeamMember.team_id == team.id)
        .all()
    )
    members_desc = "\n".join(
        f"- {u.real_name or u.username}（{'组长' if m.is_leader else '组员'}，技能：{'、'.join(m.skill_tags or []) or '未填写'}）"
        for m, u in rows
    )

    from app.services.taskbook_structure import weekly_plan
    fallback = weekly_plan(tb.content)
    generated_by = "ai"
    generation_note = ""
    try:
        if body.mode == "taskbook":
            if not fallback:
                raise HTTPException(400, "任务书没有可识别的W1、W2周计划，请使用AI模式或手动创建任务")
            milestones = fallback
            generated_by = "taskbook"
        elif team.project_total_days:
            milestones = await plan_generator.generate_plan(tb.title, tb.content, members_desc, total_days=team.project_total_days)
        else:
            milestones = await plan_generator.generate_plan(tb.title, tb.content, members_desc)
    except (plan_generator.PlanParseError, LLMError) as exc:
        if body.mode == "auto" and fallback:
            milestones = fallback
            generated_by = "taskbook"
            generation_note = "AI不可用或输出不符合任务书周计划，已按原文提取；请核对任务与验收条件。"
        elif isinstance(exc, plan_generator.PlanParseError):
            raise HTTPException(502, "AI 生成失败（输出无法解析），请重试或手动创建任务")
        elif str(exc) == "LLM_UNCONFIGURED":
            raise HTTPException(503, "AI 生成暂未开放：服务配置缺失，请联系助教开启后再试")
        else:
            logger.warning("规划模型不可用 team=%s", team.id)
            raise HTTPException(502, "AI 服务暂时不可用，请稍后重试；若持续失败请联系助教")
    # 模型请求期间不占用组锁；落库前加锁并重新查询版本，避免并发生成同版本。
    _lock_plan_team(db, team.id)
    _require_latest_taskbook(db, team.id, tb.id)
    db.refresh(team)

    last = db.query(func.max(ResearchPlan.version)).filter(ResearchPlan.team_id == team.id).scalar() or 0
    plan = ResearchPlan(
        team_id=team.id,
        task_book_id=tb.id,
        version=last + 1,
        content={"milestones": milestones, "generation_note": generation_note},
        generated_by=generated_by,
    )
    db.add(plan)
    db.flush()

    day = team.project_start_date or datetime.date.today()
    total_weight = sum(tk["suggest_days"] for ms in milestones for tk in ms["tasks"])
    running_days = 0
    for ms in milestones:
        for order, tk in enumerate(ms["tasks"], start=1):
            running_days += tk["suggest_days"]
            db.add(
                PlanTask(
                    plan_id=plan.id,
                    milestone=ms["name"],
                    title=tk["title"],
                    description=tk["description"],
                    role_tag=tk["role_tag"],
                    status="todo",
                    due_date=day + datetime.timedelta(days=(
                        max(0, math.ceil(running_days / total_weight * team.project_total_days) - 1)
                        if team.project_total_days else running_days)),
                    sort_order=order,
                )
            )
    db.commit()
    db.refresh(plan)
    tasks = (
        db.query(PlanTask)
        .filter(PlanTask.plan_id == plan.id)
        .order_by(PlanTask.milestone.asc(), PlanTask.sort_order.asc())
        .all()
    )
    return _plan_out(plan, tasks)


# ---------------------------------------------------------------- 看板任务


def _lock_plan_team(db: Session, team_id: int) -> None:
    # Use the same lock as generation so a plan cannot become historical mid-write.
    if db.get_bind().dialect.name == "sqlite":
        # SQLite ignores SELECT FOR UPDATE. Reserve its write lock before reading task fields.
        db.execute(update(Team).where(Team.id == team_id).values(id=Team.id, updated_at=Team.updated_at))
    else:
        db.query(Team.id).filter(Team.id == team_id).with_for_update().one()


def _require_latest_taskbook(db: Session, team_id: int, book_id: int) -> None:
    latest_id = (
        db.query(TaskBook.id).filter_by(team_id=team_id).order_by(TaskBook.version.desc()).limit(1).scalar()
    )
    if latest_id != book_id:
        raise HTTPException(409, "任务书版本已更新，请刷新后使用最新任务书生成规划")


def _team_task_or_404(db: Session, team_id: int, task_id: int, *, current_only: bool = True) -> PlanTask:
    task = db.get(PlanTask, task_id)
    plan = db.get(ResearchPlan, task.plan_id) if task else None
    if task is None or plan is None or plan.team_id != team_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "任务不存在")
    if current_only:
        current = _current_plan(db, team_id)
        if current is None or task.plan_id != current.id:
            raise HTTPException(409, "历史规划只读，请刷新后操作当前规划")
    return task


@plan_router.post("/tasks")
def create_task(
    body: PlanTaskIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """组长直接创建；组员提交申请，审批通过后才创建。"""
    team = get_student_team(db, user)
    _lock_plan_team(db, team.id)
    plan = _current_plan(db, team.id)
    if not _member(db, user).is_leader:
        from app.api.task_requests import propose
        return propose(db, user, team, "create", {"plan_id": plan.id if plan else None,
                                                "task": body.model_dump(mode="json")})
    if plan is None:
        plan = ResearchPlan(
            team_id=team.id,
            task_book_id=None,
            version=1,
            content={"milestones": [{"name": body.milestone, "tasks": []}]},
            generated_by="manual",
        )
        db.add(plan)
        db.flush()
    sort_order = (
        db.query(func.max(PlanTask.sort_order))
        .filter(PlanTask.plan_id == plan.id, PlanTask.milestone == body.milestone)
        .scalar()
        or 0
    ) + 1
    task = PlanTask(
        plan_id=plan.id,
        milestone=body.milestone,
        title=body.title,
        description=body.description,
        role_tag=plan_generator.normalize_role_tag(body.role_tag),
        status="todo",
        due_date=body.due_date,
        sort_order=sort_order,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return _task_out(task)


@plan_router.patch("/tasks/{task_id}")
def patch_task(
    task_id: int,
    body: PlanTaskPatch,
    revision: str | None = Header(default=None, alias="X-Task-Revision"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """更新任务字段/状态（全组可用）。"""
    team = get_student_team(db, user)
    _lock_plan_team(db, team.id)
    task = _team_task_or_404(db, team.id, task_id)
    _require_task_revision(task, revision)
    fields = body.model_dump(exclude_unset=True)
    for field, value in fields.items():
        if value is None and field not in ("role_tag", "due_date"):
            raise HTTPException(400, "该字段不能清空")
        setattr(task, field, value)
    db.flush()
    result = _task_out(task)
    db.commit()
    return result


@plan_router.delete("/tasks/{task_id}")
def delete_task(
    task_id: int,
    revision: str | None = Header(default=None, alias="X-Task-Revision"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """组长直接删除；组员提交申请，审核前保留任务。"""
    team = get_student_team(db, user)
    _lock_plan_team(db, team.id)
    task = _team_task_or_404(db, team.id, task_id)
    _require_task_revision(task, revision)
    if not _member(db, user).is_leader:
        from app.api.task_requests import propose, snapshot
        return propose(db, user, team, "delete", {"tasks": [snapshot(task)]})
    db.delete(task)
    db.commit()
    return {"ok": True}


@taskbooks_router.post("/import")
def import_task_book(file: UploadFile, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.services.document_import import MAX_BYTES, extract
    get_student_team(db, user)
    _leader_only(db, user)
    data = file.file.read(MAX_BYTES + 1)
    if not data or len(data) > MAX_BYTES:
        raise HTTPException(400, "文件为空或超过 10 MB")
    return extract(file.filename, data)
