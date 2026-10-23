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


def _get_or_create_session(
    db: Session, team: Team, user: User, session_id: int | None, message: str, title_prefix: str = ""
) -> ChatSession:
    """会话：新建或校验归属（run_chat / run_consult 共用）。"""
    if session_id is None:
        session = ChatSession(
            team_id=team.id, user_id=user.id, title=f"{title_prefix}{message[:30]}", status="active"
        )
        db.add(session)
        db.commit()
        db.refresh(session)
        return session
    session = db.get(ChatSession, session_id)
    if session is None or session.team_id != team.id:
        raise ValueError("会话不存在或不属于本组")
    if session.status == "archived":
        raise ValueError("该会话已归档，请先恢复后再继续")
    return session


async def run_chat(
    db: Session,
    user: User,
    team: Team,
    body_message: str,
    session_id: int | None,
    forced_role: str | None,
    source_override: str | None = None,
) -> AsyncIterator[str]:
    """完整的单轮对话编排，产出 SSE 事件流。"""
    # 1. 会话：新建或校验归属
    try:
        session = _get_or_create_session(db, team, user, session_id, body_message)
    except ValueError as e:
        yield sse_event("error", {"message": str(e)})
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

    if source_override:
        route_source = source_override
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


async def run_consult(
    db: Session,
    user: User,
    team: Team,
    body_message: str,
    session_id: int | None,
    roles: list[str],
) -> AsyncIterator[str]:
    """会诊模式：勾选 ≥2 角色独立串行作答（互不可见），调度者最后汇总。

    SSE 序列：meta → N×(segment → delta…) → segment(summary) → delta… → done。
    每段各落一条 ChatMessage（route_source='consult'，agent_role=角色），历史按行还原分段。
    """
    # 1. 会话：新建或校验归属（会诊会话标题加标记，便于侧栏识别）
    try:
        session = _get_or_create_session(db, team, user, session_id, body_message, title_prefix="[会诊]")
    except ValueError as e:
        yield sse_event("error", {"message": str(e)})
        return

    # 2. 用户消息落库（会诊不命中 FAQ、不路由、不沉淀候选）
    db.add(ChatMessage(session_id=session.id, sender="user", content=body_message))
    db.commit()

    # 3. 各角色人设与独立上下文（先全部构建，保证角色间互不可见）
    prepared: list[tuple[AgentPersona, list[dict]]] = []
    for role_code in roles:
        persona = get_persona(db, role_code)
        if persona is None:  # 兜底：人设缺失时用通用提示词
            persona = AgentPersona(role_code=role_code, role_name=role_code, system_prompt="你是一位研发指导专家。")
        messages = build_messages(db, team, persona, session, body_message)
        messages.insert(1, {"role": "system", "content": (
            f"这是多角色会诊中的独立回答段。你当前仅担任{persona.role_name}，"
            "只从自己的专业视角作答，不扮演其他角色或按组员分段。"
            "其他专家会独立回答，调度者最后汇总；请遵守用户要求的篇幅。"
        )})
        prepared.append((persona, messages))

    def _summary_messages(answers: list[tuple[str, str]]) -> list[dict]:
        persona = get_persona(db, "dispatcher")
        if persona is None:
            persona = AgentPersona(role_code="dispatcher", role_name="调度者", system_prompt="你是研发团队的调度者，负责汇总会诊意见。")
        parts = "\n\n".join(f"【{name}的观点】\n{content}" for name, content in answers)
        return [
            {"role": "system", "content": f"{persona.system_prompt}\n\n【团队背景】\n{_team_context(db, team)}"},
            {
                "role": "user",
                "content": (
                    f"团队成员针对问题「{body_message}」的会诊观点如下：\n\n{parts}\n\n"
                    "请汇总以上各位角色的观点：先给出一致结论，再列出分歧点，最后给出下一步行动建议。"
                ),
            },
        ]

    yield sse_event(
        "meta",
        {
            "session_id": session.id,
            "route": {
                "role_code": "consult",
                "role_name": "多角色会诊",
                "source": "consult",
                "roles": [{"role_code": p.role_code, "role_name": p.role_name} for p, _ in prepared],
            },
        },
    )

    # 4. 各角色串行作答（分段流式，逐段落库）
    answers: list[tuple[str, str]] = []
    tokens_total = {"prompt_tokens": 0, "completion_tokens": 0}
    for index, (persona, messages) in enumerate(prepared, start=1):
        yield sse_event(
            "segment",
            {
                "role_code": persona.role_code,
                "role_name": persona.role_name,
                "index": index,
                "total": len(prepared) + 1,
            },
        )
        usage_box: dict = {}
        full: list[str] = []
        try:
            async for delta in stream_chat(messages, usage_box=usage_box):
                full.append(delta)
                yield sse_event("delta", {"content": delta})
        except LLMError as e:
            # 技术细节只进日志（同 docs/02 错误文案约定）；失败即中止后续角色
            logger.error("会诊角色回答失败 session=%s role=%s: %s", session.id, persona.role_code, e)
            yield sse_event("error", {"message": FRIENDLY_LLM_ERROR})
            content = FALLBACK_REPLY
            db.add(
                ChatMessage(
                    session_id=session.id,
                    sender="agent",
                    agent_role=persona.role_code,
                    route_source="consult",
                    content=content,
                )
            )
            if session.title == "新会话":
                session.title = f"[会诊]{body_message[:27]}"
            session.last_role = "dispatcher"
            db.commit()
            return
        content = "".join(full)
        answers.append((persona.role_name, content))
        tokens_total["prompt_tokens"] += usage_box.get("prompt_tokens") or 0
        tokens_total["completion_tokens"] += usage_box.get("completion_tokens") or 0
        db.add(
            ChatMessage(
                session_id=session.id,
                sender="agent",
                agent_role=persona.role_code,
                route_source="consult",
                content=content,
                tokens=(usage_box.get("prompt_tokens") or 0) + (usage_box.get("completion_tokens") or 0) or None,
                tokens_in=usage_box.get("prompt_tokens"),
            )
        )
        db.commit()

    # 5. 调度者汇总段
    summary_persona = get_persona(db, "dispatcher")
    yield sse_event(
        "segment",
        {
            "role_code": "dispatcher",
            "role_name": summary_persona.role_name if summary_persona else "调度者",
            "index": len(prepared) + 1,
            "total": len(prepared) + 1,
            "summary": True,
        },
    )
    usage_box: dict = {}
    full: list[str] = []
    try:
        async for delta in stream_chat(_summary_messages(answers), usage_box=usage_box):
            full.append(delta)
            yield sse_event("delta", {"content": delta})
    except LLMError as e:
        logger.error("会诊汇总失败 session=%s: %s", session.id, e)
        yield sse_event("error", {"message": FRIENDLY_LLM_ERROR})
        content = FALLBACK_REPLY
    else:
        content = "".join(full)
    tokens_total["prompt_tokens"] += usage_box.get("prompt_tokens") or 0
    tokens_total["completion_tokens"] += usage_box.get("completion_tokens") or 0
    db.add(
        ChatMessage(
            session_id=session.id,
            sender="agent",
            agent_role="dispatcher",
            route_source="consult",
            content=content,
            tokens=(usage_box.get("prompt_tokens") or 0) + (usage_box.get("completion_tokens") or 0) or None,
            tokens_in=usage_box.get("prompt_tokens"),
        )
    )
    if session.title == "新会话":
        session.title = f"[会诊]{body_message[:27]}"
    session.last_role = "dispatcher"
    db.commit()

    yield sse_event(
        "done",
        {
            "session_id": session.id,
            "role_code": "dispatcher",
            "role_name": "调度者",
            "tokens_in": tokens_total["prompt_tokens"] or None,
            "tokens_out": tokens_total["completion_tokens"] or None,
        },
    )
