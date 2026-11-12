"""共享的单次分析与快照落库入口，供手动刷新和后续调度任务调用。"""
import hashlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy.exc import IntegrityError

from app.config import settings
from app.models import PlanTask, ProgressSnapshot, ResearchPlan, SourceArchive, TaskBook, Team
from app.services.llm_gateway import chat_once
from app.services.progress.analyzer import collect_repo_features
from app.services.progress.evaluation import build_graph
from app.services.progress.source import FEATURE_VERSION, MAX_UPLOAD, analyze_zip


def verified_features(archive):
    """Check retained evidence before assessment; upgrade derived features only.

    Existing snapshots contain copied evidence and are never rewritten.
    """
    path = Path(settings.SOURCE_ARCHIVE_DIR) / archive.storage_key
    try:
        digest = hashlib.sha256()
        size = 0
        with path.open('rb') as stream:
            while block := stream.read(1024 * 1024):
                size += len(block)
                if size > MAX_UPLOAD:
                    raise ValueError('留存源码超过限制，请重新上传')
                digest.update(block)
    except OSError:
        raise ValueError('留存源码不可读取，请重新上传后再评估') from None
    if digest.hexdigest() != archive.sha256:
        raise ValueError('留存源码校验不一致，请重新上传后再评估')
    if archive.features.get('feature_version') != FEATURE_VERSION:
        archive.features = analyze_zip(path)
    return archive.features


def archive_out(a):
    return {"id": a.id, "filename": a.filename, "sha256": a.sha256,
            "uploaded_at": a.uploaded_at.isoformat() + "Z", "net_lines_delta": a.net_lines_delta,
            "source_files": a.features["source_files"], "total_source_lines": a.features["total_source_lines"]}


class AssessmentConflict(Exception):
    pass


def find_requested_snapshot(db, team_id, user_id, request_key):
    return db.query(ProgressSnapshot).filter_by(
        team_id=team_id, request_user_id=user_id, request_key=request_key
    ).first()


def _replay(db, team_id, user_id, request_key, source):
    if request_key is not None:
        existing = find_requested_snapshot(db, team_id, user_id, request_key)
        if existing and (existing.metrics or {}).get("source") != source:
            raise AssessmentConflict("此请求已用于另一种源码，请重新发起评估")
        return existing
    return None


async def analyze_and_snapshot(db, team, trigger="manual", source="zip", *, chat=None, now=None,
                               request_user_id=None, request_key=None):
    """调用方负责鉴权；每次调用使用独立Session，成功提交，异常由调用方回滚。

    source="zip" 基于最新上传的源码包（默认）；source="git" 基于绑定的公开仓库
    浅克隆（commit 活跃度 + 同构静态结构）。PostgreSQL行锁串行化同组分析；
    定时同日去重由scheduled_day唯一索引与事务保证。
    chat仅用于注入现有网关或离线测试，不新建独立模型通道。
    """
    if trigger not in {"manual", "scheduled"}:
        raise ValueError("不支持的快照触发方式")
    if source not in {"zip", "git"}:
        raise ValueError("不支持的进度数据来源")
    team_id = team.id
    existing = _replay(db, team_id, request_user_id, request_key, source)
    if existing:
        return existing
    team = db.query(Team).filter(Team.id == team_id).populate_existing().with_for_update(nowait=True).one()
    existing = _replay(db, team_id, request_user_id, request_key, source)
    if existing:
        return existing
    now = now or datetime.now(timezone.utc)
    scheduled_day = now.astimezone(timezone(timedelta(hours=8))).date() if trigger == "scheduled" else None
    if scheduled_day:
        existing = db.query(ProgressSnapshot).filter_by(team_id=team.id, scheduled_day=scheduled_day).first()
        if existing:
            return existing
    if source == "git":
        if not team.repo_url:
            raise ValueError("请先在进度页绑定 Git 仓库地址")
        try:
            features = collect_repo_features(team.repo_url)
        except (ValueError, RuntimeError) as exc:
            raise ValueError(str(exc)) from None
        archive = None
    else:
        archive = db.query(SourceArchive).filter(SourceArchive.team_id == team.id).order_by(SourceArchive.id.desc()).first()
        if not archive:
            raise ValueError("请先上传本地源码ZIP")
        verified_features(archive)
        features = archive.features
    plan = db.query(ResearchPlan).filter(ResearchPlan.team_id == team.id).order_by(ResearchPlan.version.desc()).first()
    tasks = db.query(PlanTask).filter(PlanTask.plan_id == plan.id).order_by(PlanTask.id).all() if plan else []
    book = db.query(TaskBook).filter(TaskBook.team_id == team.id).order_by(TaskBook.version.desc()).first()
    recent = db.query(SourceArchive).filter(SourceArchive.team_id == team.id,
        SourceArchive.uploaded_at >= (now - timedelta(days=7)).replace(tzinfo=None),
        SourceArchive.uploaded_at <= now.replace(tzinfo=None)).all() if source == "zip" else []
    features = {k: v for k, v in features.items() if k != "manifest"}
    evidence_tree = features["tree"]
    evidence_tree_truncated = features.get("tree_truncated", False)
    features["tree"] = features["tree"][:100]
    # Bound the combined filename context for locally hosted small models.
    features["tree"] = [p[:200] for p in features["tree"]]
    task_data = [{"id": t.id, "title": t.title, "status": t.status, "description": t.description,
                  "milestone": t.milestone, "due_date": t.due_date.isoformat() if t.due_date else None} for t in tasks]
    task_progress = sum(t.status == "done" for t in tasks) / len(tasks) if tasks else None
    taskbook = {"id": book.id, "version": book.version, "title": book.title, "content": book.content,
                "source_metadata": book.source_metadata} if book else None
    result = (await build_graph(chat or chat_once).ainvoke({"features": features, "tasks": task_data,
        "task_progress": task_progress, "taskbook": taskbook, "plan_id": plan.id if plan else None,
        "start": team.project_start_date, "total": team.project_total_days, "now": now}))["result"]
    if source == "git":
        metrics_activity = {"commits_7d": features["commits_7d"], "uploads_7d": None,
                            "net_loc_7d": features["loc_add"] - features["loc_del"]}
    else:
        metrics_activity = {"commits_7d": None, "uploads_7d": len(recent),
                            "net_loc_7d": sum(a.net_lines_delta for a in recent)}
    metrics = {**metrics_activity, "task_progress": task_progress,
        "window_start": (now - timedelta(days=7)).isoformat(), "window_end": now.isoformat(),
        "markers": features["markers"], "diagnostics": features.get("diagnostics", []),
        "source_files": features["source_files"], "total_source_lines": features["total_source_lines"],
        "schedule": result["schedule"], "rule": result["rule"], "model": result["model"],
        "assessment_mode": ("review" if result["alignment"] == "mismatch" else
                            "llm" if result["model"] else "rule_fallback"),
        "evidence_alignment": result["alignment"], "warning": result["warning"],
        "next_steps": result["next_steps"], "algorithm_version": "git-evidence-v1" if source == "git" else "zip-evidence-v3",
        "source": source,
        "evidence": {"archive": archive_out(archive) if archive else None,
            "repo_url": team.repo_url if source == "git" else None,
            "recent_commits": features.get("recent_commits", [])[:10] if source == "git" else None,
            "git_tree": features.get("git_tree") if source == "git" else None,
            "plan_id": plan.id if plan else None,
            "plan_version": plan.version if plan else None, "plan_taskbook_id": plan.task_book_id if plan else None,
            "taskbook": taskbook, "tasks": task_data, "tree": evidence_tree,
            "tree_truncated": evidence_tree_truncated, "code_evidence": features.get("code_evidence", []),
            "diagnostics": features.get("diagnostics", []), "model_name": settings.DEEPSEEK_MODEL if result["model"] else None,
            "limitations": ["任务状态为人工自报；未执行代码、测试或部署。",
                "工期为自然日线性计划，时间流逝不增加完成度。",
                "静态结构评分不能代表功能验收结果。",
                "模型最多读取项目书前12000字、前100个任务和截断目录。"]}}
    if book and plan and book.id != plan.task_book_id:
        metrics["evidence"]["limitations"].append("最新项目书与当前规划的关联版本不一致，请核对或重新生成规划。")
    if source == "git":
        metrics["evidence"]["limitations"].append(
            "Git模式：活跃度来自公开仓库浅克隆（前200个提交），未核验提交者身份；静态结构未执行代码。")
    snapshot = ProgressSnapshot(team_id=team.id, scheduled_day=scheduled_day, snapshot_at=now.replace(tzinfo=None), stage=result["stage"],
        progress_pct=result["progress_pct"], metrics=metrics, trigger=trigger, detail=result["detail"],
        request_user_id=request_user_id if request_key is not None else None, request_key=request_key)
    db.add(snapshot)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = _replay(db, team_id, request_user_id, request_key, source)
        if existing:
            return existing
        if scheduled_day:
            existing = db.query(ProgressSnapshot).filter_by(team_id=team.id, scheduled_day=scheduled_day).first()
            if existing:
                return existing
        raise
    db.refresh(snapshot)
    return snapshot
