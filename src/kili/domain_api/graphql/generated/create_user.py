from typing import Optional

from pydantic import Field

from .base_model import BaseModel


class CreateUser(BaseModel):
    create_user: Optional["CreateUserCreateUser"] = Field(alias="createUser")


class CreateUserCreateUser(BaseModel):
    id: str
    email: str


CreateUser.model_rebuild()
