"""进度感知：本地源码ZIP、工期基线、模型状态及不可变证据快照。"""
import hashlib
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_student_team
from app.api.progress_route import ProgressRoute
from app.config import settings
from app.database import get_db
from app.models import (
    ProgressSnapshot,
    SourceArchive,
    Team,
    TeamMember,
    User,
)
from app.schemas.progress import ScheduleIn
from app.services.llm_gateway import LLMError, chat_once
from app.services.progress.evaluation import schedule_status
from app.services.progress.job import analyze_and_snapshot, archive_out
from app.services.progress.source import MAX_UPLOAD, analyze_zip

progress_router = APIRouter(prefix="/progress", tags=["progress"], route_class=ProgressRoute)


def _member_team(db, user, team_id):
    team = get_student_team(db, user)
    if team.id != team_id:
        raise HTTPException(404, "课题组不存在")
    return team


def _leader(db, user, team):
    member = db.query(TeamMember).filter(TeamMember.team_id == team.id, TeamMember.student_id == user.id).first()
    if not member or not member.is_leader:
        raise HTTPException(403, "仅组长可修改项目工期")


def _lock(db, team):
    try:
        db.query(Team).filter(Team.id == team.id).populate_existing().with_for_update(nowait=True).one()
    except OperationalError:
        db.rollback()
        raise HTTPException(409, "本组正在上传或分析，请稍后重试")


def _snapshot_out(s):
    return {"id": s.id, "snapshot_at": s.snapshot_at.isoformat() + "Z",
            "stage": s.stage, "progress_pct": float(s.progress_pct) if s.progress_pct is not None else None,
            "metrics": s.metrics or {}, "detail": s.detail, "trigger": s.trigger}





@progress_router.post("/{team_id}/repo", deprecated=True)
def retired_repo(team_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _member_team(db, user, team_id)
    raise HTTPException(400, "已改为上传本地源码ZIP，请使用 /archives 接口")


@progress_router.put("/{team_id}/schedule")
def save_schedule(team_id: int, body: ScheduleIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    team = _member_team(db, user, team_id)
    _leader(db, user, team)
    _lock(db, team)
    team.project_start_date, team.project_total_days = body.start_date, body.total_days
    db.commit()
    return schedule_status(body.start_date, body.total_days, datetime.now(timezone.utc))


@progress_router.get("/{team_id}/model")
def model_status(team_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _member_team(db, user, team_id)
    return {"local": settings.LLM_LOCAL, "model": settings.DEEPSEEK_MODEL,
            "configured": settings.LLM_LOCAL or bool(settings.DEEPSEEK_API_KEY),
            "timeout_seconds": settings.LLM_TIMEOUT}


@progress_router.post("/{team_id}/model/test")
async def test_model(team_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _member_team(db, user, team_id)
    try:
        text, _ = await chat_once([{"role": "user", "content": '只返回JSON：{"ok":true}'}], temperature=0, max_tokens=32)
        # Only a fixed synthetic message is sent; project data is not included in this probe.
        if not text.strip():
            raise LLMError("模型返回空内容")
        return {"ok": True, "model": settings.DEEPSEEK_MODEL, "detail": "模型已响应；评估时仍需通过结构化校验"}
    except (LLMError, ValueError, TypeError, KeyError):
        raise HTTPException(400, "AI 服务暂时不可用，本次仍可使用规则评估；若持续失败请联系管理员")


@progress_router.post("/{team_id}/archives", status_code=201)
def upload_archive(team_id: int, file: UploadFile = File(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    team = _member_team(db, user, team_id)
    _lock(db, team)
    filename = (file.filename or "").replace("\\", "/").split("/")[-1][:200]
    if not filename.lower().endswith(".zip"):
        raise HTTPException(400, "请上传.zip源码压缩包")
    folder = Path(settings.SOURCE_ARCHIVE_DIR)
    folder.mkdir(parents=True, exist_ok=True)
    key = uuid.uuid4().hex + ".zip"
    path = folder / key
    size, digest = 0, hashlib.sha256()
    committed = False
    try:
        with path.open("xb") as output:
            while block := file.file.read(1024 * 1024):
                size += len(block)
                if size > MAX_UPLOAD:
                    raise HTTPException(413, "源码ZIP不能超过50 MB")
                output.write(block)
                digest.update(block)
        features = analyze_zip(path)
        previous = db.query(SourceArchive).filter(SourceArchive.team_id == team.id).order_by(SourceArchive.id.desc()).first()
        delta = features["total_source_lines"] - (previous.features["total_source_lines"] if previous else 0)
        row = SourceArchive(team_id=team.id, filename=filename, storage_key=key, sha256=digest.hexdigest(),
                            uploaded_by=user.id, uploaded_at=datetime.now(timezone.utc).replace(tzinfo=None),
                            features=features, net_lines_delta=delta)
        db.add(row)
        db.commit()
        committed = True
        db.refresh(row)
        return archive_out(row)
    except ValueError as exc:
        if not committed:
            path.unlink(missing_ok=True)
        db.rollback()
        raise HTTPException(400, str(exc))
    except Exception:
        if not committed:
            path.unlink(missing_ok=True)
        db.rollback()
        raise
    finally:
        file.file.close()


@progress_router.post("/{team_id}/refresh")
async def refresh_progress(team_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    team = _member_team(db, user, team_id)
    try:
        snapshot = await analyze_and_snapshot(db, team, chat=chat_once)
        return _snapshot_out(snapshot)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(400, str(exc))
    except OperationalError:
        db.rollback()
        raise HTTPException(409, "本组正在上传或分析，请稍后重试")


@progress_router.get("/{team_id}")
def get_progress(team_id: int, limit: int = 30, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    team = _member_team(db, user, team_id)
    history = db.query(ProgressSnapshot).filter(ProgressSnapshot.team_id == team.id).order_by(ProgressSnapshot.id.desc()).limit(max(1, min(limit, 100))).all()
    archive = db.query(SourceArchive).filter(SourceArchive.team_id == team.id).order_by(SourceArchive.id.desc()).first()
    member = db.query(TeamMember).filter(TeamMember.team_id == team.id, TeamMember.student_id == user.id).first()
    return {"current": _snapshot_out(history[0]) if history else None,
            "history": [_snapshot_out(s) for s in history], "archive": archive_out(archive) if archive else None,
            "schedule": schedule_status(team.project_start_date, team.project_total_days, datetime.now(timezone.utc)),
            "is_leader": bool(member and member.is_leader)}
