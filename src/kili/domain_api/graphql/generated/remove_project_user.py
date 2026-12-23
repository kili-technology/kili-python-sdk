from typing import Optional

from pydantic import Field

from .base_model import BaseModel


class RemoveProjectUser(BaseModel):
    delete_from_roles: Optional["RemoveProjectUserDeleteFromRoles"] = Field(
        alias="deleteFromRoles"
    )


class RemoveProjectUserDeleteFromRoles(BaseModel):
    id: str


RemoveProjectUser.model_rebuild()
