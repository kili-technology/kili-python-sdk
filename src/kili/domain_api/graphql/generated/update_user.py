from typing import Optional

from pydantic import Field

from .base_model import BaseModel


class UpdateUser(BaseModel):
    update_properties_in_user: Optional["UpdateUserUpdatePropertiesInUser"] = Field(
        alias="updatePropertiesInUser"
    )


class UpdateUserUpdatePropertiesInUser(BaseModel):
    id: str
    email: str


UpdateUser.model_rebuild()
