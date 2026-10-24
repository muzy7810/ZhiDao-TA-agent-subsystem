"""管理员端统计：LLM 用量按日聚合、存储概况、用户规模（管理员端首块）。"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.config import settings
from app.database import get_db
from app.models import (
    AgentPersona,
    AgentPersonaHistory,
    ChatMessage,
    ChatSession,
    CommonQuestion,
    Notification,
    NotificationRead,
    OperationLog,
    PlanTask,
    ProgressSnapshot,
    ResearchPlan,
    RiskRecord,
    SourceArchive,
    TaskBook,
    TaskRequest,
    Team,
    TeamMember,
    User,
)
from app.services.llm_gateway import LLMError, chat_once

admin_router = APIRouter(prefix="/admin", tags=["admin"])

# 存储概况按业务顺序展示（模型 → 表名）
_STORAGE_TABLES = [
    ("user", User),
    ("team", Team),
    ("team_member", TeamMember),
    ("agent_persona", AgentPersona),
    ("agent_persona_history", AgentPersonaHistory),
    ("chat_session", ChatSession),
    ("chat_message", ChatMessage),
    ("task_book", TaskBook),
    ("research_plan", ResearchPlan),
    ("plan_task", PlanTask),
    ("task_request", TaskRequest),
    ("progress_snapshot", ProgressSnapshot),
    ("source_archive", SourceArchive),
    ("common_question", CommonQuestion),
    ("risk_record", RiskRecord),
    ("operation_log", OperationLog),
    ("notification", Notification),
    ("notification_read", NotificationRead),
]


@admin_router.get("/stats")
def admin_stats(
    user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    """LLM 调用次数/Token 按日聚合（近 14 天 + 累计）、存储概况、用户数。

    口径：sender='agent' 且 route_source != 'faq' 的消息记为一次 LLM 调用
    （FAQ 直答与用户消息不计；LLM 失败的降级消息计入调用次数、tokens 为 0）。
    """
    # 按日聚合（近 14 天，倒序）
    daily_rows = (
        db.query(
            func.date(ChatMessage.created_at),
            func.count(ChatMessage.id),
            func.coalesce(func.sum(ChatMessage.tokens_in), 0),
            func.coalesce(func.sum(ChatMessage.tokens), 0),
        )
        .filter(ChatMessage.sender == "agent", ChatMessage.route_source != "faq")
        .group_by(func.date(ChatMessage.created_at))
        .order_by(func.date(ChatMessage.created_at).desc())
        .limit(14)
        .all()
    )
    llm_daily = [
        {
            "date": str(day),
            "calls": calls,
            "tokens_in": int(tokens_in or 0),
            # tokens 存的是 入+出，减去入得输出侧
            "tokens_out": int((tokens_total or 0) - (tokens_in or 0)),
        }
        for day, calls, tokens_in, tokens_total in daily_rows
    ]
    total_row = (
        db.query(func.count(ChatMessage.id), func.coalesce(func.sum(ChatMessage.tokens), 0))
        .filter(ChatMessage.sender == "agent", ChatMessage.route_source != "faq")
        .first()
    )
    llm_total = {"calls": total_row[0], "tokens_total": int(total_row[1] or 0)}

    role_rows = db.query(User.role, func.count(User.id)).group_by(User.role).all()
    users = {"total": sum(c for _, c in role_rows), "by_role": {r: c for r, c in role_rows}}

    storage = [{"table": name, "rows": db.query(model).count()} for name, model in _STORAGE_TABLES]
    return {"llm_daily": llm_daily, "llm_total": llm_total, "users": users, "storage": storage}


@admin_router.get("/model")
def model_status(user: User = Depends(require_roles("admin"))):
    return {"local": settings.LLM_LOCAL, "model": settings.DEEPSEEK_MODEL,
            "configured": settings.LLM_LOCAL or bool(settings.DEEPSEEK_API_KEY),
            "timeout_seconds": settings.LLM_TIMEOUT}


@admin_router.post("/model/test")
async def test_model(user: User = Depends(require_roles("admin"))):
    try:
        text, _ = await chat_once([{"role": "user", "content": '只返回JSON：{"ok":true}'}], temperature=0, max_tokens=32)
        # Only a fixed synthetic message is sent; project data is not included in this probe.
        if not text.strip():
            raise LLMError("模型返回空内容")
        return {"ok": True, "model": settings.DEEPSEEK_MODEL, "detail": "模型已响应；评估时仍需通过结构化校验"}
    except (LLMError, ValueError, TypeError, KeyError):
        raise HTTPException(400, "AI 服务暂时不可用，本次仍可使用规则评估；若持续失败请联系管理员")


@admin_router.get("/scheduler")
def scheduler_status(user: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    from app.services.scheduler import status
    row = db.query(OperationLog).filter_by(action="scheduled_run").order_by(OperationLog.id.desc()).first()
    return {**status(), "last_run": {"at": row.created_at.isoformat() + "Z", "result": row.detail} if row else None}
