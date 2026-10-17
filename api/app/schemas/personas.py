from pydantic import BaseModel, Field


class PersonaPutIn(BaseModel):
    """人设卡保存（产生新版本）。"""

    system_prompt: str = Field(min_length=1, max_length=8000)
    role_name: str | None = Field(default=None, max_length=50)
    description: str | None = Field(default=None, max_length=200)
    status: str | None = Field(default=None, pattern="^(enabled|disabled)$")


class PersonaTestIn(BaseModel):
    """试问调试：不落库，system_prompt 缺省用当前已存版本。"""

    question: str = Field(min_length=1, max_length=4000)
    system_prompt: str | None = Field(default=None, max_length=8000)
