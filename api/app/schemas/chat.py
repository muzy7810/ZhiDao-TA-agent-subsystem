from typing import Annotated

from pydantic import UUID4, BaseModel, Field, StringConstraints


class ChatIn(BaseModel):
    session_id: int | None = None
    request_key: UUID4 | None = None
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
    role_code: str | None = Field(default=None, max_length=30)
    consult_roles: list[str] = Field(default_factory=list, max_length=4)


class SessionPatchIn(BaseModel):
    status: str = Field(pattern="^(active|archived)$")
