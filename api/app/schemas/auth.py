from typing import Annotated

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
