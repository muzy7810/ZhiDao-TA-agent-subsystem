from datetime import date

from pydantic import BaseModel, Field, StrictInt, model_validator


class ScheduleIn(BaseModel):
    start_date: date
    total_days: StrictInt = Field(ge=1, le=3650)

    @model_validator(mode="after")
    def valid_range(self):
        if not 2000 <= self.start_date.year <= 2090:
            raise ValueError("开始日期应在2000至2090年之间")
        return self
