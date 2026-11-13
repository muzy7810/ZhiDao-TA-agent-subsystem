"""可追溯风险规则：ZIP活动与旧Git证据分开，不重新读取或执行学生代码。"""
from datetime import datetime, timedelta, timezone

from sqlalchemy.exc import IntegrityError

from app.models import ProgressSnapshot, RiskRecord, SourceArchive, Team

UTC = timezone.utc


def utc(value):
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def signals(snapshot, archive=None, now=None, *, activity_archive=None):
    now = now or datetime.now(UTC)
    metrics = snapshot.metrics or {}
    output = []
    if (metrics.get("assessment_mode") != "rule_fallback"
            and metrics.get("evidence_alignment") != "mismatch"
            and snapshot.progress_pct is not None and float(snapshot.progress_pct) < 20):
        output.append(("progress_lag", "high", f"快照#{snapshot.id}估计完成度{snapshot.progress_pct}%，低于20%规则线；需结合工期核实。",
                       "对照研究规划补齐核心里程碑，必要时联系助教调整范围。"))
    commits = metrics.get("commits_7d")
    evidence = metrics.get("evidence") or {}
    git_source = metrics.get("source") == "git"
    if git_source:
        archive = activity_archive = None
    active_upload = activity_archive or archive
    if active_upload is not None:
        # Snapshot evidence and the latest upload have different clocks.
        if utc(now) - utc(active_upload.uploaded_at) >= timedelta(days=3):
            output.append(("no_activity", "medium", f"源码版本#{active_upload.id}已至少3天未更新；仅表示上传活动，无法判断本地开发是否停止。",
                           "请上传当前源码或向助教说明进展，不要用重复评估代替源码更新。"))
    elif commits == 0 and utc(now) - utc(snapshot.snapshot_at) >= timedelta(days=3):
        output.append(("no_activity", "medium", f"旧Git快照#{snapshot.id}记录近7天零提交且快照已至少3天未更新，当前活动需核实。",
                       "请更新源码或说明当前进展。"))
    markers = metrics.get("markers", metrics.get("features", {}).get("markers", {}))
    if archive is not None:
        markers = archive.features.get("markers", {})
        # ZIP不含可信commit数：有源码且完整扫描确认无测试即提示缺少结构证据。
        active = archive.features.get("source_files", 0) > 0
    else:
        active = git_source and (metrics.get("source_files") or 0) > 0
    if active and not evidence.get("tree_truncated") and markers.get("test") is False:
        origin = f"快照#{snapshot.id}"
        if archive is not None:
            origin = f"源码版本#{archive.id}"
        elif evidence.get("git_tree") and evidence.get("repo_url"):
            origin = f"Git 仓库 {evidence['repo_url']} 的目录版本 {evidence['git_tree']}"
        output.append(("test_missing", "medium", f"{origin}的完整结构扫描未发现测试文件；不表示实际测试一定不存在。",
                       "补充核心链路测试及执行记录；如测试在其他仓库，请向助教提供证据。"))
    return output


def scan_risks(db, teams=None, now=None):
    created = skipped = 0
    for team in teams if teams is not None else db.query(Team).all():
        # PG锁住同组扫描；部分唯一索引同时保护SQLite与并发提交。
        db.query(Team).filter_by(id=team.id).with_for_update().one()
        snapshot = db.query(ProgressSnapshot).filter_by(team_id=team.id).order_by(ProgressSnapshot.id.desc()).first()
        if snapshot is None:
            continue
        metrics = snapshot.metrics or {}
        evidence_archive = ((metrics.get("evidence") or {}).get("archive") or {}).get("id")
        archive = latest_upload = None
        if metrics.get("source") != "git" and (evidence_archive or metrics.get("source") == "zip"):
            archives = db.query(SourceArchive).filter_by(team_id=team.id)
            if evidence_archive:
                archive = archives.filter_by(id=evidence_archive).first()
            latest_upload = archives.order_by(SourceArchive.id.desc()).first()
        for kind, level, description, suggestion in signals(snapshot, archive, now, activity_archive=latest_upload):
            # A staff disposition applies to this evidence. A new snapshot (or upload
            # for inactivity) can surface a new signal, but rescanning the same cannot.
            existing = db.query(RiskRecord.id).filter_by(team_id=team.id, risk_type=kind)
            if existing.filter((RiskRecord.status == "open") | (RiskRecord.description == description)).first():
                skipped += 1
                continue
            try:
                with db.begin_nested():
                    db.add(RiskRecord(team_id=team.id, risk_type=kind, level=level,
                                     description=description, suggestion=suggestion))
                    db.flush()
                created += 1
            except IntegrityError:
                skipped += 1
    db.commit()
    return {"created": created, "skipped": skipped}
