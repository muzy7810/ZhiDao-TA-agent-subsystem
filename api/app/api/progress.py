"""进度感知：本地源码ZIP、工期基线、模型状态及不可变证据快照。"""
import asyncio
import hashlib
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

import anyio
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
from app.schemas.progress import RefreshIn, RepoIn, ScheduleIn
from app.services.llm_gateway import chat_once
from app.services.progress.analyzer import validate_repo_url
from app.services.progress.evaluation import schedule_status
from app.services.progress.job import (
    AssessmentConflict,
    analyze_and_snapshot,
    archive_out,
    find_requested_snapshot,
)
from app.services.progress.source import MAX_UPLOAD, analyze_zip

progress_router = APIRouter(prefix="/progress", tags=["progress"], route_class=ProgressRoute)


def _member_team(db, user, team_id):
    team = get_student_team(db, user)
    if team.id != team_id:
        raise HTTPException(404, "课题组不存在")
    return team


def _github_available():
    return shutil.which("git") is not None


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





@progress_router.post("/{team_id}/repo")
def bind_repo(team_id: int, body: RepoIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """绑定/解绑本组共享的公开 Git 仓库；绑定后组内刷新可直接拉取 commit 历史。"""
    team = _member_team(db, user, team_id)
    url = (body.repo_url or "").strip()
    if url:
        if not _github_available():
            raise HTTPException(503, "暂时无法从 GitHub 读取源码，请上传 ZIP。")
        try:
            url = validate_repo_url(url)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        team.repo_url = url
        message = "仓库已绑定，全组生效；可在下方一键刷新 GitHub 进度"
    else:
        team.repo_url = None
        message = "已解除仓库绑定"
    db.commit()
    return {"repo_url": team.repo_url, "message": message}


@progress_router.put("/{team_id}/schedule")
def save_schedule(team_id: int, body: ScheduleIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    team = _member_team(db, user, team_id)
    _leader(db, user, team)
    _lock(db, team)
    team.project_start_date, team.project_total_days = body.start_date, body.total_days
    db.commit()
    return schedule_status(body.start_date, body.total_days, datetime.now(timezone.utc))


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
        previous = db.query(SourceArchive).filter(SourceArchive.team_id == team.id).order_by(SourceArchive.id.desc()).first()
        if previous and previous.sha256 == digest.hexdigest():
            # Retrying an unchanged upload must not reset genuine source activity.
            # Keep the retained bytes recoverable if a prior copy was lost/corrupt.
            old_path = folder / previous.storage_key
            path.replace(old_path)
            result = {**archive_out(previous), 'reused': True}
            db.rollback()
            return result
        features = analyze_zip(path)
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
async def refresh_progress(team_id: int, body: RefreshIn | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    team = _member_team(db, user, team_id)
    source = body.source if body else "zip"
    request_key = str(body.request_key) if body and body.request_key else None
    if source == "git" and not _github_available():
        receipt = find_requested_snapshot(db, team.id, user.id, request_key) if request_key else None
        if receipt:
            if (receipt.metrics or {}).get("source") != source:
                raise HTTPException(409, "此请求已用于另一种源码，请重新发起评估")
            return _snapshot_out(receipt)
        raise HTTPException(503, "暂时无法从 GitHub 读取源码，请上传 ZIP。")
    try:
        snapshot = await anyio.to_thread.run_sync(
            lambda: asyncio.run(analyze_and_snapshot(db, team, source=source, chat=chat_once,
                                                     request_user_id=user.id, request_key=request_key)))
        return _snapshot_out(snapshot)
    except AssessmentConflict as exc:
        db.rollback()
        raise HTTPException(409, str(exc))
    except ValueError as exc:
        db.rollback()
        raise HTTPException(400, str(exc))
    except OperationalError:
        db.rollback()
        raise HTTPException(409, "本组正在上传或分析，请稍后重试")


@progress_router.get("/{team_id}")
def get_progress(team_id: int, limit: int = 30, request_key: uuid.UUID | None = None,
                 user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    team = _member_team(db, user, team_id)
    history = db.query(ProgressSnapshot).filter(ProgressSnapshot.team_id == team.id).order_by(ProgressSnapshot.id.desc()).limit(max(1, min(limit, 100))).all()
    archive = db.query(SourceArchive).filter(SourceArchive.team_id == team.id).order_by(SourceArchive.id.desc()).first()
    member = db.query(TeamMember).filter(TeamMember.team_id == team.id, TeamMember.student_id == user.id).first()
    receipt = find_requested_snapshot(db, team.id, user.id, str(request_key)) if request_key else None
    return {"current": _snapshot_out(history[0]) if history else None,
            "requested_snapshot": _snapshot_out(receipt) if receipt else None,
            "history": [_snapshot_out(s) for s in history], "archive": archive_out(archive) if archive else None,
            "repo_url": team.repo_url,
            "github_available": _github_available(),
            "schedule": schedule_status(team.project_start_date, team.project_total_days, datetime.now(timezone.utc)),
            "is_leader": bool(member and member.is_leader)}
