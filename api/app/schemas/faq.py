"""FAQ 管理入参模型。"""
from pydantic import BaseModel, Field, field_validator


class _TagsMixin(BaseModel):
    tags: list[str] = Field(default_factory=list, max_length=8)

    @field_validator("tags")
    @classmethod
    def _clean(cls, v: list[str]) -> list[str]:
        items = [s.strip() for s in v if s.strip()]
        for s in items:
            if len(s) > 20:
                raise ValueError("单个标签不超过 20 字")
        return items


class FaqCreateIn(_TagsMixin):
    question: str = Field(min_length=2, max_length=500)
    answer: str = Field(min_length=1, max_length=5000)


class FaqConfirmIn(_TagsMixin):
    question: str = Field(min_length=2, max_length=500)
    answer: str = Field(min_length=1, max_length=5000)


class FaqPatchIn(_TagsMixin):
    question: str | None = Field(default=None, max_length=500)
    answer: str | None = Field(default=None, max_length=5000)
    status: str | None = Field(default=None, pattern="^(confirmed|disabled)$")
