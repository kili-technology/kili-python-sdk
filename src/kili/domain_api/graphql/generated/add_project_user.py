from typing import Optional

from pydantic import Field

from .base_model import BaseModel
from .enums import ProjectRole


class AddProjectUser(BaseModel):
    append_to_roles: Optional["AddProjectUserAppendToRoles"] = Field(
        alias="appendToRoles"
    )


class AddProjectUserAppendToRoles(BaseModel):
    id: str
    roles: Optional[list["AddProjectUserAppendToRolesRoles"]]


class AddProjectUserAppendToRolesRoles(BaseModel):
    id: str
    role: ProjectRole
    user: "AddProjectUserAppendToRolesRolesUser"


class AddProjectUserAppendToRolesRolesUser(BaseModel):
    id: str
    email: str


AddProjectUser.model_rebuild()
AddProjectUserAppendToRoles.model_rebuild()
AddProjectUserAppendToRolesRoles.model_rebuild()
