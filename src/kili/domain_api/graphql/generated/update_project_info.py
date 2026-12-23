from typing import Optional

from pydantic import Field

from .base_model import BaseModel


class UpdateProjectInfo(BaseModel):
    update_properties_in_project: Optional[
        "UpdateProjectInfoUpdatePropertiesInProject"
    ] = Field(alias="updatePropertiesInProject")


class UpdateProjectInfoUpdatePropertiesInProject(BaseModel):
    id: str
    title: Optional[str]
    description: Optional[str]
    instructions: Optional[str]


UpdateProjectInfo.model_rebuild()
