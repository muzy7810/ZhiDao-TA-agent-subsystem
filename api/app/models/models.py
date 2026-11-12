"""13 张表，一次建齐（V0.1 写入前 6 张 + agent_persona；其余仅建表不接业务）。

按《Z-03 项目规划书 v2.0》第 4.2 节设计。
"""
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base

# PostgreSQL 下仍为 BIGINT；SQLite（本地冒烟）下退化为 INTEGER 以支持自增主键
BigIntPK = BigInteger().with_variant(Integer(), "sqlite")


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )


# ---------------------------------------------------------------- 用户与组织


class User(TimestampMixin, Base):
    __tablename__ = "user"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    real_name: Mapped[str] = mapped_column(String(50), nullable=False, default="")
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # admin/teacher/ta/student
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    must_change_password: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    auth_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")


class Team(TimestampMixin, Base):
    __tablename__ = "team"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    team_no: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    ta_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("user.id"), nullable=True)
    created_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    repo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)  # 组内共享 Git 仓库地址
    project_start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    project_total_days: Mapped[int | None] = mapped_column(Integer, nullable=True)


class TeamMember(TimestampMixin, Base):
    __tablename__ = "team_member"
    __table_args__ = (UniqueConstraint("team_id", "student_id", name="uq_team_student"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    team_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("team.id"), nullable=False, index=True)
    student_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("user.id"), nullable=False)
    is_leader: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    skill_tags: Mapped[list | None] = mapped_column(JSON, nullable=True)


# ---------------------------------------------------------------- 任务书（V0.2 接业务）


class TaskBook(TimestampMixin, Base):
    __tablename__ = "task_book"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    team_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("team.id"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    file_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source_metadata: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


# ---------------------------------------------------------------- 智能体


class AgentPersona(TimestampMixin, Base):
    __tablename__ = "agent_persona"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    role_code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False, index=True)
    role_name: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    system_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    tools: Mapped[list | None] = mapped_column(JSON, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="enabled")
    updated_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)


class AgentPersonaHistory(Base):
    """人设卡版本历史：每次保存记录一个曾生效版本（v1 起完整连续），当前行 = 最新版。"""

    __tablename__ = "agent_persona_history"
    __table_args__ = (UniqueConstraint("persona_id", "version", name="uq_persona_version"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    persona_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("agent_persona.id"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    role_name: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    system_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    tools: Mapped[list | None] = mapped_column(JSON, nullable=True)
    updated_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


# ---------------------------------------------------------------- 会话与消息


class ChatSession(TimestampMixin, Base):
    __tablename__ = "chat_session"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    team_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("team.id"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("user.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False, default="新会话")
    last_role: Mapped[str | None] = mapped_column(String(30), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")  # active/archived


class ChatMessage(Base):
    __tablename__ = "chat_message"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("chat_session.id"), nullable=False, index=True
    )
    sender: Mapped[str] = mapped_column(String(10), nullable=False)  # user/agent/system
    agent_role: Mapped[str | None] = mapped_column(String(30), nullable=True)
    route_source: Mapped[str | None] = mapped_column(String(20), nullable=True)  # forced/l1/l3/keep/fallback
    content: Mapped[str] = mapped_column(Text, nullable=False)
    tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tokens_in: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


# ---------------------------------------------------------------- 研究规划（V0.2 接业务）


class ResearchPlan(TimestampMixin, Base):
    __tablename__ = "research_plan"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    team_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("team.id"), nullable=False, index=True)
    task_book_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("task_book.id"), nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    content: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # 里程碑与任务结构化内容
    generated_by: Mapped[str] = mapped_column(String(20), nullable=False, default="ai")


class PlanTask(TimestampMixin, Base):
    __tablename__ = "plan_task"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    plan_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("research_plan.id"), nullable=False, index=True)
    milestone: Mapped[str] = mapped_column(String(100), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    role_tag: Mapped[str | None] = mapped_column(String(30), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="todo")
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


# ---------------------------------------------------------------- 进度感知（V0.2 接业务）


class SourceArchive(Base):
    __tablename__ = "source_archive"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    team_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("team.id"), index=True)
    filename: Mapped[str] = mapped_column(String(200))
    storage_key: Mapped[str] = mapped_column(String(100), unique=True)
    sha256: Mapped[str] = mapped_column(String(64))
    uploaded_by: Mapped[int] = mapped_column(BigInteger, ForeignKey("user.id"))
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    features: Mapped[dict] = mapped_column(JSON)
    net_lines_delta: Mapped[int] = mapped_column(Integer)


class ProgressSnapshot(Base):
    __tablename__ = "progress_snapshot"
    __table_args__ = (
        Index("uq_team_scheduled_day", "team_id", "scheduled_day", unique=True),
        Index("uq_progress_request", "team_id", "request_user_id", "request_key", unique=True),
    )
    request_user_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    request_key: Mapped[str | None] = mapped_column(String(36), nullable=True)

    scheduled_day: Mapped[date | None] = mapped_column(Date, nullable=True)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    team_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("team.id"), nullable=False, index=True)
    snapshot_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    stage: Mapped[str] = mapped_column(String(50), nullable=False, default="")
    progress_pct: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    metrics: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    trigger: Mapped[str] = mapped_column(String(20), nullable=False, default="scheduled")
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)


# ---------------------------------------------------------------- 指导闭环（V0.3 接业务）


class CommonQuestion(TimestampMixin, Base):
    __tablename__ = "common_question"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    team_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("team.id"), nullable=True, index=True)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False, default="")
    tags: Mapped[list | None] = mapped_column(JSON, nullable=True)
    frequency: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="candidate")  # candidate/confirmed


class RiskRecord(Base):
    __tablename__ = "risk_record"
    __table_args__ = (Index("uq_open_team_risk", "team_id", "risk_type", unique=True,
                           postgresql_where=text("status = 'open'"), sqlite_where=text("status = 'open'")),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    team_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("team.id"), nullable=False, index=True)
    risk_type: Mapped[str] = mapped_column(String(30), nullable=False)
    level: Mapped[str] = mapped_column(String(10), nullable=False, default="low")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    suggestion: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    detected_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class OperationLog(Base):
    __tablename__ = "operation_log"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(50), nullable=False)
    target: Mapped[str | None] = mapped_column(String(100), nullable=True)
    detail: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    ip: Mapped[str | None] = mapped_column(String(50), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), index=True)
