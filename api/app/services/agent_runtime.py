"""智能体运行时：路由 → 组装上下文 → SSE 流式回答 → 消息落库。"""
import json
import logging
from collections.abc import AsyncIterator

from sqlalchemy.orm import Session

from app.config import settings
from app.models import AgentPersona, ChatMessage, ChatSession, Team, TeamMember, User
from app.services import router as router_svc
from app.services.faq_matcher import match_confirmed, record_candidate
from app.services.llm_gateway import LLMError, stream_chat

logger = logging.getLogger(__name__)

FALLBACK_REPLY = (
    "抱歉，AI 服务暂时不可用（可能是网络波动或额度问题）。"
    "你的问题已记录，请稍后重试；若持续失败请联系助教检查 LLM 配置。"
)
# 面向学生的错误话术：技术细节（Key/HTTP 码/响应体）只进后端日志
FRIENDLY_LLM_ERROR = "AI 助教暂时休息，请稍后重试；若持续失败请联系助教处理。"


def sse_event(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def get_persona(db: Session, role_code: str) -> AgentPersona | None:
    return (
        db.query(AgentPersona)
        .filter(AgentPersona.role_code == role_code, AgentPersona.status == "enabled")
        .first()
    )


def _team_context(db: Session, team: Team) -> str:
    members = (
        db.query(TeamMember, User)
        .join(User, User.id == TeamMember.student_id)
        .filter(TeamMember.team_id == team.id)
        .all()
    )
    lines = [f"- {u.real_name or u.username}（{'组长' if m.is_leader else '组员'}，技能：{'、'.join(m.skill_tags or []) or '未填写'}）" for m, u in members]
    return f"课题组：{team.name}（{team.team_no}）\n成员：\n" + "\n".join(lines)


def build_messages(db: Session, team: Team, persona: AgentPersona, session: ChatSession, question: str) -> list[dict]:
    history = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session.id)
        .order_by(ChatMessage.id.desc())
        .limit(settings.HISTORY_WINDOW)
        .all()
    )
    history.reverse()
    system = (
        f"{persona.system_prompt}\n\n【团队背景】\n{_team_context(db, team)}\n"
        "回答基于以上背景可适度个性化，但不得编造未提供的信息。"
    )
    messages = [{"role": "system", "content": system}]
    messages += [{"role": "user" if m.sender == "user" else "assistant", "content": m.content} for m in history]
    messages.append({"role": "user", "content": question})
    return messages


async def run_chat(
    db: Session,
    user: User,
    team: Team,
    body_message: str,
    session_id: int | None,
    forced_role: str | None,
) -> AsyncIterator[str]:
    """完整的单轮对话编排，产出 SSE 事件流。"""
    # 1. 会话：新建或校验归属
    if session_id is None:
        session = ChatSession(
            team_id=team.id, user_id=user.id, title=body_message[:30], status="active"
        )
        db.add(session)
        db.commit()
        db.refresh(session)
    else:
        session = db.get(ChatSession, session_id)
        if session is None or session.team_id != team.id:
            yield sse_event("error", {"message": "会话不存在或不属于本组"})
            return
        if session.status == "archived":
            yield sse_event("error", {"message": "该会话已归档，请先恢复后再继续"})
            return

    # 2. 用户消息落库
    db.add(ChatMessage(session_id=session.id, sender="user", content=body_message))
    db.commit()

    # 2.5 FAQ 命中：直接返回标准答案（不路由、不调用 LLM，省 token 且答案一致）
    faq = match_confirmed(db, body_message)
    if faq is not None:
        if session.title == "新会话":
            session.title = body_message[:30]
            db.commit()
        yield sse_event(
            "meta",
            {
                "session_id": session.id,
                "route": {"role_code": "faq", "role_name": "常见问题", "source": "faq", "faq_id": faq.id},
            },
        )
        yield sse_event("delta", {"content": faq.answer})
        db.add(
            ChatMessage(
                session_id=session.id,
                sender="agent",
                agent_role="faq",
                route_source="faq",
                content=faq.answer,
            )
        )
        db.commit()
        yield sse_event(
            "done",
            {"session_id": session.id, "role_code": "faq", "role_name": "常见问题", "tokens_in": None, "tokens_out": None},
        )
        return

    # 3. 路由
    try:
        role_code, route_source = await router_svc.route_question(
            body_message, forced_role=forced_role, last_role=session.last_role
        )
    except Exception:
        logger.warning("路由失败，降级默认角色 session=%s", session.id, exc_info=True)
        role_code, route_source = "backend", "fallback"

    persona = get_persona(db, role_code)
    if persona is None:  # 兜底：人设缺失时用通用提示词
        persona = AgentPersona(
            role_code=role_code, role_name=role_code, system_prompt="你是一位研发指导专家。"
        )

    yield sse_event(
        "meta",
        {
            "session_id": session.id,
            "route": {
                "role_code": persona.role_code,
                "role_name": persona.role_name,
                "source": route_source,
            },
        },
    )

    # 4. 流式回答
    messages = build_messages(db, team, persona, session, body_message)
    usage_box: dict = {}
    full = []
    try:
        async for delta in stream_chat(messages, usage_box=usage_box):
            full.append(delta)
            yield sse_event("delta", {"content": delta})
    except LLMError as e:
        # 技术细节（Key 配置/HTTP 状态/响应体）只进后端日志，学生只看友好话术
        if settings.DEEPSEEK_API_KEY == "":
            logger.error("LLM 未配置（DEEPSEEK_API_KEY 缺失），对话降级 session=%s", session.id)
        else:
            logger.error("LLM 流式回答失败 session=%s role=%s: %s", session.id, persona.role_code, e)
        yield sse_event("error", {"message": FRIENDLY_LLM_ERROR})
        content = FALLBACK_REPLY
    else:
        content = "".join(full)

    # 5. 助手消息落库 + 会话状态更新
    db.add(
        ChatMessage(
            session_id=session.id,
            sender="agent",
            agent_role=persona.role_code,
            route_source=route_source,
            content=content,
            tokens=(usage_box.get("prompt_tokens") or 0) + (usage_box.get("completion_tokens") or 0) or None,
            tokens_in=usage_box.get("prompt_tokens"),
        )
    )
    session.last_role = persona.role_code
    if session.title == "新会话":
        session.title = body_message[:30]
    db.commit()

    yield sse_event(
        "done",
        {
            "session_id": session.id,
            "role_code": persona.role_code,
            "role_name": persona.role_name,
            "tokens_in": usage_box.get("prompt_tokens"),
            "tokens_out": usage_box.get("completion_tokens"),
        },
    )

    # 6. 未命中 FAQ 的问题沉淀为候选（含 LLM 失败轮次；candidate 有人工审核兜底）
    record_candidate(db, body_message)
