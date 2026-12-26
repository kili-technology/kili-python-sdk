from typing import Optional

from pydantic import Field

from .base_model import BaseModel
from .enums import ProjectRole


class UpdateProjectUser(BaseModel):
    update_properties_in_role: Optional["UpdateProjectUserUpdatePropertiesInRole"] = (
        Field(alias="updatePropertiesInRole")
    )


class UpdateProjectUserUpdatePropertiesInRole(BaseModel):
    id: str
    role: ProjectRole
    user: "UpdateProjectUserUpdatePropertiesInRoleUser"


class UpdateProjectUserUpdatePropertiesInRoleUser(BaseModel):
    id: str
    email: str


UpdateProjectUser.model_rebuild()
UpdateProjectUserUpdatePropertiesInRole.model_rebuild()
