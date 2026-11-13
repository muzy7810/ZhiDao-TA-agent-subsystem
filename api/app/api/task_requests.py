"""Atomic task proposals and explicitly scoped bulk actions."""

import datetime
import hashlib
import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_student_team
from app.database import get_db
from app.models import OperationLog, PlanTask, ResearchPlan, TaskRequest, TeamMember, User
from app.schemas.plans import PlanTaskIn, PlanTaskPatch

router = APIRouter(prefix="/plan", tags=["task-requests"])


def snapshot(t):
    from app.api.plans import _task_fields

    return _task_fields(t)


def propose(db, user, team, action, payload):
    key = hashlib.sha256(
        json.dumps([team.id, user.id, action, payload], sort_keys=True).encode()
    ).hexdigest()
    old = db.query(TaskRequest).filter_by(pending_key=key).first()
    if old:
        return {"pending": True, "request_id": old.id}
    row = TaskRequest(
        team_id=team.id, applicant_id=user.id, action=action, payload=payload, pending_key=key
    )
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        row = db.query(TaskRequest).filter_by(pending_key=key).one()
    return {"pending": True, "request_id": row.id}


def output(r, db):
    applicant = db.get(User, r.applicant_id)
    return {
        "id": r.id,
        "applicant_id": r.applicant_id,
        "applicant": applicant.real_name if applicant else "",
        "action": r.action,
        "payload": r.payload,
        "status": r.status,
        "reason": r.reason,
        "created_at": r.created_at.isoformat(),
        "reviewer_id": r.reviewer_id,
    }


@router.get("/requests")
def requests(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.api.plans import _member

    team = get_student_team(db, user)
    q = db.query(TaskRequest).filter_by(team_id=team.id)
    if not _member(db, user).is_leader:
        q = q.filter_by(applicant_id=user.id)
    return [output(r, db) for r in q.order_by(TaskRequest.id.desc()).limit(200)]


class Review(BaseModel):
    decision: Literal["approved", "rejected"]
    reason: str = Field(default="", max_length=500)


@router.post("/requests/{request_id}/review")
def review(
    request_id: int,
    body: Review,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.api.plans import _current_plan, _leader_only, _lock_plan_team

    team = get_student_team(db, user)
    _leader_only(db, user)
    _lock_plan_team(db, team.id)
    r = db.query(TaskRequest).filter_by(id=request_id, team_id=team.id).first()
    if r is None:
        raise HTTPException(404, "申请不存在")
    if r.applicant_id == user.id:
        raise HTTPException(403, "不能审核自己的申请")
    if r.status != "pending":
        return output(r, db)
    changed = (
        db.query(TaskRequest)
        .filter_by(id=r.id, status="pending")
        .update(
            {
                "status": body.decision,
                "pending_key": None,
                "reviewer_id": user.id,
                "reason": body.reason,
                "reviewed_at": datetime.datetime.now(),
            },
            synchronize_session=False,
        )
    )
    if not changed:
        db.rollback()
        db.refresh(r)
        return output(r, db)
    if body.decision == "approved":
        if not db.query(TeamMember).filter_by(team_id=team.id, student_id=r.applicant_id).first():
            db.rollback()
            raise HTTPException(409, "申请人已不在本组，请驳回此申请")
        payload = r.payload
        if r.action == "create":
            plan = _current_plan(db, team.id)
            if (plan.id if plan else None) != payload["plan_id"]:
                db.rollback()
                raise HTTPException(409, "规划版本已变化，请驳回后重新申请")
            if plan is None:
                plan = ResearchPlan(team_id=team.id, version=1, generated_by="manual", content={})
                db.add(plan)
                db.flush()
            values = PlanTaskIn(**payload["task"]).model_dump()
            from app.services.plan_generator import normalize_role_tag

            values["role_tag"] = normalize_role_tag(values.get("role_tag"))
            db.add(PlanTask(plan_id=plan.id, **values))
        else:
            tasks = []
            current = _current_plan(db, team.id)
            for before in payload["tasks"]:
                t = db.query(PlanTask).filter_by(id=before["id"]).with_for_update().first()
                p = db.get(ResearchPlan, t.plan_id) if t else None
                if not t or not p or p.team_id != team.id or snapshot(t) != before:
                    db.rollback()
                    raise HTTPException(409, "任务已修改或删除，请驳回后重新申请")
                if current is None or t.plan_id != current.id:
                    db.rollback()
                    raise HTTPException(409, "规划版本已变化，请驳回后重新申请")
                tasks.append(t)
            for t in tasks:
                db.delete(t)
    db.add(
        OperationLog(
            user_id=user.id,
            action="task_request_review",
            target=f"request:{r.id}",
            detail={"decision": body.decision},
        )
    )
    db.commit()
    db.refresh(r)
    return output(r, db)


class Bulk(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task_ids: list[int] = Field(min_length=1, max_length=100)
    action: Literal["edit", "delete"]
    patch: PlanTaskPatch | None = None
    revisions: dict[int, str] | None = Field(default=None, max_length=100)


@router.post("/tasks/bulk")
def bulk(body: Bulk, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.api.plans import (
        _current_plan,
        _lock_plan_team,
        _member,
        _require_task_revision,
        _team_task_or_404,
    )

    team = get_student_team(db, user)
    _lock_plan_team(db, team.id)
    tasks = [_team_task_or_404(db, team.id, i, current_only=False) for i in dict.fromkeys(body.task_ids)]
    if len({t.plan_id for t in tasks}) != 1:
        raise HTTPException(400, "批量操作只能针对同一规划版本")
    current = _current_plan(db, team.id)
    if current is None or tasks[0].plan_id != current.id:
        raise HTTPException(409, "历史规划只读，请刷新后操作当前规划")
    if body.revisions is not None:
        if body.revisions.keys() != {t.id for t in tasks}:
            raise HTTPException(400, "批量操作缺少所选任务的版本")
        for t in tasks:
            _require_task_revision(t, body.revisions[t.id])
    if body.action == "delete" and not _member(db, user).is_leader:
        return propose(db, user, team, "delete", {"tasks": [snapshot(t) for t in tasks]})
    if body.action == "edit":
        fields = body.patch.model_dump(exclude_unset=True) if body.patch else {}
        if not fields:
            raise HTTPException(400, "请明确选择要修改的字段")
        for key, value in fields.items():
            if value is None and key not in ("role_tag", "due_date"):
                raise HTTPException(400, "该字段不能清空")
        for t in tasks:
            for k, v in fields.items():
                setattr(t, k, v)
    else:
        for t in tasks:
            db.delete(t)
    db.add(
        OperationLog(
            user_id=user.id,
            action="task_bulk_" + body.action,
            target=f"team:{team.id}",
            detail={"task_ids": [t.id for t in tasks]},
        )
    )
    db.commit()
    return {"pending": False, "affected": len(tasks)}
