"""进度感知接口：仓库绑定（组内共享）、手动刷新、快照查询。"""
import logging

import anyio
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database import get_db
from app.models import PlanTask, ProgressSnapshot, ResearchPlan, Team, TeamMember, User
from app.services.llm_gateway import LLMError, chat_once
from app.services.progress import analyzer

logger = logging.getLogger(__name__)

progress_router = APIRouter(prefix="/progress", tags=["progress"])


class RepoIn(BaseModel):
    repo_url: str = Field(min_length=4, max_length=500)


def _member_team(db: Session, user: User, team_id: int) -> Team:
    """校验 user 归属 team_id，否则 404（防越权探测）。"""
    team = db.get(Team, team_id)
    member = (
        db.query(TeamMember).filter(TeamMember.student_id == user.id).first()
        if team
        else None
    )
    if team is None or member is None or member.team_id != team.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "课题组不存在")
    return team


def _task_progress(db: Session, team_id: int) -> float | None:
    """plan_task 完成率（0-1）；无规划返回 None。"""
    plan = (
        db.query(ResearchPlan)
        .filter(ResearchPlan.team_id == team_id)
        .order_by(ResearchPlan.version.desc())
        .first()
    )
    if plan is None:
        return None
    total = db.query(PlanTask).filter(PlanTask.plan_id == plan.id).count()
    if total == 0:
        return None
    done = db.query(PlanTask).filter(PlanTask.plan_id == plan.id, PlanTask.status == "done").count()
    return done / total


def _snapshot_out(s: ProgressSnapshot) -> dict:
    return {
        "id": s.id,
        "snapshot_at": s.snapshot_at.isoformat(),
        "stage": s.stage,
        "progress_pct": float(s.progress_pct) if s.progress_pct is not None else None,
        "metrics": s.metrics or {},
        "detail": s.detail,
    }


@progress_router.post("/{team_id}/repo")
def bind_repo(
    team_id: int,
    body: RepoIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """绑定/更新本组 Git 仓库地址（组内共享，一次绑定全组生效）。"""
    team = _member_team(db, user, team_id)
    try:
        team.repo_url = analyzer.validate_repo_url(body.repo_url)
    except ValueError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    db.commit()
    return {"ok": True, "repo_url": team.repo_url}


@progress_router.post("/{team_id}/refresh")
async def refresh_progress(
    team_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """立即分析仓库并生成进度快照（规则层 + LLM 层融合，无 Key 自动降级）。"""
    team = _member_team(db, user, team_id)
    if not team.repo_url:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "本组尚未绑定 Git 仓库，请先绑定")

    try:
        # clone 可达数十秒，放线程池执行，避免阻塞事件循环冻结整个 API
        features = await anyio.to_thread.run_sync(analyzer.extract_features, team.repo_url)
    except ValueError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    except Exception as e:
        # 克隆/分析异常细节（网络、git 报错）只进日志，学生看友好话术
        logger.error("仓库分析失败 team=%s repo=%s: %s", team.id, team.repo_url, e, exc_info=True)
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "仓库暂时无法分析：请确认仓库地址可公开访问后重试；若持续失败请联系助教"
        )

    task_progress = _task_progress(db, team.id)
    rule_stage, rule_progress = analyzer.rule_stage_progress(features, task_progress)

    llm_stage, llm_progress, llm_reason = None, None, ""
    prompt = (
        "你是课题进度评估专家。根据仓库特征判断当前开发阶段与进度百分比。\n"
        f"阶段只能选：{'、'.join(analyzer.STAGE_OPTIONS)}。\n"
        f"目录结构摘要：\n{features['tree_summary'][:1500]}\n"
        f"标志性文件：{', '.join(features['markers']) or '无'}\n"
        f"近 7 天 commit：{features['commits_7d']} 个，代码净增 {features['loc_add'] - features['loc_del']} 行\n"
        f"最近提交：{'; '.join(features['log_lines'][:10]) or '无'}\n"
        "只输出 JSON：{\"stage\": \"阶段\", \"progress\": 0-100 的整数, \"reason\": \"50 字内判定依据\"}"
    )
    try:
        text, _usage = await chat_once(
            [{"role": "user", "content": prompt}], temperature=0.1, max_tokens=150
        )
        judgement = analyzer.parse_llm_judgement(text)
        if judgement:
            llm_stage, llm_progress, llm_reason = (
                judgement["stage"],
                judgement["progress"],
                judgement["reason"],
            )
    except LLMError:
        pass  # 无 Key / LLM 不可用 → 纯规则层降级

    if llm_progress is not None:
        progress_pct = round(0.5 * rule_progress + 0.5 * llm_progress, 1)
        stage = llm_stage if llm_progress >= rule_progress - 10 else rule_stage
        detail = f"规则层 {rule_progress}%（阶段 {rule_stage}）+ LLM 层 {llm_progress}%（{llm_reason}）"
    else:
        progress_pct = rule_progress
        stage = rule_stage
        detail = "规则层判定（LLM 未启用）"

    snapshot = ProgressSnapshot(
        team_id=team.id,
        stage=stage,
        progress_pct=progress_pct,
        metrics={
            "commits_7d": features["commits_7d"],
            "loc_add_7d": features["loc_add"],
            "loc_del_7d": features["loc_del"],
            "net_loc_7d": features["loc_add"] - features["loc_del"],
            "task_progress": round(task_progress, 2) if task_progress is not None else None,
        },
        trigger="manual",
        detail=detail,
    )
    db.add(snapshot)
    db.commit()
    db.refresh(snapshot)
    return _snapshot_out(snapshot)


@progress_router.get("/{team_id}")
def get_progress(
    team_id: int,
    limit: int = 30,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """本组进度：当前状态 + 历史快照（组内共享）。"""
    team = _member_team(db, user, team_id)
    history = (
        db.query(ProgressSnapshot)
        .filter(ProgressSnapshot.team_id == team.id)
        .order_by(ProgressSnapshot.id.desc())
        .limit(max(1, min(limit, 100)))
        .all()
    )
    current = history[0] if history else None
    return {
        "repo_url": team.repo_url,
        "current": _snapshot_out(current) if current else None,
        "history": [_snapshot_out(s) for s in history],
    }
