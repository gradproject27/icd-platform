"""Request and response shapes of accounts and login (P0-03)."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints, field_validator

from app.contracts import UserRole
from app.contracts.audit import NON_USER_ACTORS
from app.contracts.common import UtcDatetime

Username = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_lower=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{1,63}$"
    ),
]
Password = Annotated[SecretStr, Field(max_length=1024)]


class _Shape(BaseModel):
    model_config = ConfigDict(extra="forbid")


def assignable(role: UserRole) -> UserRole:
    if role == UserRole.SECURITY_ENGINEER:
        raise ValueError("this role is retired; use one of the five roles")
    return role


class LoginRequest(_Shape):
    username: Annotated[str, Field(max_length=256)]
    password: Password


class PasswordChange(_Shape):
    current_password: Password
    new_password: Password


class UserAccount(_Shape):
    username: str
    role: UserRole
    disabled: bool
    must_change_password: bool
    locked: bool
    created_at: UtcDatetime
    updated_at: UtcDatetime


class UserList(_Shape):
    items: list[UserAccount]


class UserCreate(_Shape):
    username: Username
    role: UserRole
    password: Password = Field(description="A first password; it must be changed at first login.")

    _role = field_validator("role")(assignable)

    @field_validator("username")
    @classmethod
    def _not_reserved(cls, value: str) -> str:
        if value in NON_USER_ACTORS:
            raise ValueError("this name is reserved")
        return value


class UserUpdate(_Shape):
    role: UserRole | None = None
    disabled: bool | None = None
    unlock: bool = False
    password: Password | None = Field(
        default=None, description="A new first password; it must be changed at the next login."
    )

    @field_validator("role")
    @classmethod
    def _assignable(cls, value: UserRole | None) -> UserRole | None:
        return None if value is None else assignable(value)
