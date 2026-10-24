"""单worker定时任务。每组独立事务，日期幂等由数据库约束保证。"""
import asyncio
import logging
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from apscheduler.schedulers.background import BackgroundScheduler

from app.config import settings
from app.database import SessionLocal
from app.models import OperationLog, ProgressSnapshot, SourceArchive, Team
from app.services.progress.job import analyze_and_snapshot
from app.services.risk_engine import scan_risks

logger = logging.getLogger(__name__)
scheduler = None


def run_daily(*, now=None, session_factory=None, analyze=None):
    now = now or datetime.now(timezone.utc)
    session_factory = session_factory or SessionLocal
    analyze = analyze or analyze_and_snapshot
    result = {"created": 0, "skipped": 0, "failed": 0, "risk_created": 0}
    with session_factory() as db:
        team_ids = [row[0] for row in db.query(Team.id).filter(Team.id.in_(db.query(SourceArchive.team_id))).all()]
    for team_id in team_ids:
        with session_factory() as db:
            try:
                team = db.get(Team, team_id)
                before = db.query(ProgressSnapshot).filter_by(
                    team_id=team_id, scheduled_day=now.astimezone(ZoneInfo("Asia/Shanghai")).date()).first()
                asyncio.run(analyze(db, team, trigger="scheduled", now=now))
                result["skipped" if before else "created"] += 1
            except Exception as exc:
                db.rollback()
                result["failed"] += 1
                # 仅记异常类型，不记录模型响应、URL凭证或学生源码。
                logger.error("定时评估失败 team=%s error=%s", team_id, type(exc).__name__)
    with session_factory() as db:
        try:
            result["risk_created"] = scan_risks(db, now=now)["created"]
        except Exception as exc:
            db.rollback()
            result["failed"] += 1
            logger.error("定时风险扫描失败 error=%s", type(exc).__name__)
        db.add(OperationLog(action="scheduled_run", target="daily_snapshot", detail=result))
        db.commit()
    return result


def start_scheduler():
    global scheduler
    if not settings.SCHEDULER_ENABLED:
        return
    scheduler = BackgroundScheduler(timezone="Asia/Shanghai")
    scheduler.add_job(run_daily, "cron", hour=settings.SNAPSHOT_CRON_HOUR, minute=0,
                      id="daily_source_snapshot", replace_existing=True, max_instances=1,
                      coalesce=True, misfire_grace_time=3600)
    scheduler.start()


def stop_scheduler():
    global scheduler
    if scheduler is not None:
        scheduler.shutdown(wait=True)
        scheduler = None


def status():
    job = scheduler.get_job("daily_source_snapshot") if scheduler is not None else None
    return {"enabled": settings.SCHEDULER_ENABLED, "running": bool(scheduler and scheduler.running),
            "timezone": "Asia/Shanghai", "hour": settings.SNAPSHOT_CRON_HOUR,
            "next_run_at": job.next_run_time.isoformat() if job else None}
