from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, StrictInt, model_validator


class ScheduleIn(BaseModel):
    start_date: date
    total_days: StrictInt = Field(ge=1, le=3650)

    @model_validator(mode="after")
    def valid_range(self):
        if not 2000 <= self.start_date.year <= 2090:
            raise ValueError("开始日期应在2000至2090年之间")
        return self


class RepoIn(BaseModel):
    repo_url: str = Field(default="", max_length=500)


class RefreshIn(BaseModel):
    source: Literal["zip", "git"] = "zip"
    request_key: UUID | None = None
