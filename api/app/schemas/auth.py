from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field

from app.schemas.passwords import validate_new_password


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=128)


class ChangePasswordIn(BaseModel):
    old_password: str = Field(min_length=1, max_length=128)
    new_password: Annotated[str, AfterValidator(validate_new_password)] = Field(min_length=6, max_length=128)


class UserOut(BaseModel):
    id: int
    username: str
    real_name: str
    role: str

    model_config = {"from_attributes": True}


class LoginOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    must_change_password: bool
    user: UserOut


class DemoLoginIn(BaseModel):
    role_key: Literal[
        "admin",
        "teacher",
        "ta",
        "student_leader",
        "student_member",
    ]


class DemoRoleOut(BaseModel):
    key: str
    label: str
    username: str
    role: str
    write_scope: str
    recommendation: str


class AccountAccessOut(BaseModel):
    mode: Literal["admin_managed"] = "admin_managed"
    title: str
    summary: str
    request_url: str | None = None


class EntryOptionsOut(BaseModel):
    demo_login_enabled: bool
    demo_roles: list[DemoRoleOut]
    account_access: AccountAccessOut
