"""任务书 / 研究规划 / 看板任务 / 技能标签的入参模型。"""
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class TaskBookIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=20000)
    start_date: date | None = None
    total_days: int | None = Field(default=None, ge=1, le=3650, strict=True)


class PlanGenerateIn(BaseModel):
    task_book_id: int
    mode: Literal["ai", "auto", "taskbook"] = "ai"


class PlanTaskIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    milestone: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    role_tag: str | None = Field(default=None, max_length=30)
    due_date: date | None = None


class PlanTaskPatch(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    milestone: str | None = Field(default=None, min_length=1, max_length=100)
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    role_tag: str | None = Field(default=None, max_length=30)
    status: str | None = Field(default=None, pattern="^(todo|doing|done|blocked)$")
    due_date: date | None = None


class SkillTagsIn(BaseModel):
    skill_tags: list[str] = Field(max_length=10)

    @field_validator("skill_tags")
    @classmethod
    def _clean(cls, v: list[str]) -> list[str]:
        items = [s.strip() for s in v if s.strip()]
        if len(items) != len(set(items)):
            raise ValueError("技能标签不能重复")
        for s in items:
            if len(s) > 20:
                raise ValueError("单个标签不超过 20 字")
        return items
