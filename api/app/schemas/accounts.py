from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator

from app.schemas.passwords import validate_new_password


class AccountCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=1, max_length=50, pattern=r"^[\w.@-]+$")
    real_name: str = Field(min_length=1, max_length=50)
    role: Literal["student", "ta", "teacher", "admin"]
    password: Annotated[str, AfterValidator(validate_new_password)] = Field(min_length=8, max_length=128)

    @field_validator("username", "real_name", mode="before")
    @classmethod
    def strip_labels(cls, value):
        return value.strip() if isinstance(value, str) else value


class AccountPatch(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    real_name: str | None = Field(default=None, min_length=1, max_length=50)
    role: Literal["student", "ta", "teacher", "admin"] | None = None
    status: Literal["active", "disabled"] | None = None


class PasswordReset(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: Annotated[str, AfterValidator(validate_new_password)] = Field(min_length=8, max_length=128)
