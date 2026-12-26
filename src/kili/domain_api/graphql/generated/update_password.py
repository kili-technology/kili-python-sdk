from typing import Optional

from pydantic import Field

from .base_model import BaseModel


class UpdatePassword(BaseModel):
    update_password: Optional["UpdatePasswordUpdatePassword"] = Field(
        alias="updatePassword"
    )


class UpdatePasswordUpdatePassword(BaseModel):
    id: str
    email: str


UpdatePassword.model_rebuild()
